# Windows Local Workflow Notes (`goldbach-proofs` + Lean 4.36.0)

在 Windows + PowerShell 环境下配合 `CGandGameEngineLearner/goldbach-proofs` 使用本工具包时踩过的工程坑与稳定解法：

## 1. `gh` / `goldbach.py` 在本地代理下的 HTTP/2 断流问题
如果系统设置了全局代理（如 `127.0.0.1:7890`），`gh` 与 `tools/goldbach.py` 调用 API 时可能出现 `EOF` / `HTTP/2 stream error`。在 PowerShell 中调用前显式清空代理并关闭 Go HTTP/2 client 可稳定解决：

```powershell
$env:GODEBUG = "http2client=0"
$env:HTTP_PROXY = ""
$env:HTTPS_PROXY = ""
$env:http_proxy = ""
$env:https_proxy = ""
python tools/goldbach.py status
```

## 2. 多工作区快速复用（避免每次从 GitHub 重新克隆与重新编译 `.lake`）
同时维护主干缓存仓与多个任务工作区时，直接本地克隆干净主干再重设 `origin` 比远端克隆快一个数量级，且不会触发远端断流：

```powershell
git clone D:\goldbach-work-clean D:\goldbach-work-new
git -C D:\goldbach-work-new remote set-url origin https://github.com/CGandGameEngineLearner/goldbach-proofs.git
```

保持一个只读主干 checkout 的 `.lake` 编译缓存不动，所有本地 `compile_fast.py` 与 `verify_full_mathlib.py` 都指向它的 `--repo`，无需在每个新工作区重编 Mathlib。

## 3. 提交前必须通过的两道本地检查
1. **严格 LF 行尾**：Windows 默认容易生成 CRLF，会被上游检查拒绝；`assemble_module.py` 和 `verify_full_mathlib.py` 均内置 CRLF 强校验。
2. **全量 `import Mathlib` 模拟**：使用轻量 `grh_stub` 编译通过后，务必跑一次 `verify_full_mathlib.py --inject-mathlib`；全量 Mathlib 下可能出现更重的类型类搜索，个别复杂定理需要 `set_option maxHeartbeats 800000 in`（注意 `outside-guard.mjs` 允许 `maxHeartbeats` 选项）。
3. **取模 `%` 与守卫规则**：上游 `outside-guard.mjs` 会拦截紧贴标识符的 `%`（如 `n%d`）以及注释中的敏感保留字（如独立的 `prefix` / `axiom` / `sorry` 等）。将 `n%d` 写为带空格的 `n % d` 与原命题在 Lean 内核中**定义相等（`rfl`）**，且能干净通过守卫。

## 4. 受限沙箱 / 中文代码页（cp936）下的编码与目录问题

在 Windows 上跑 agent 时，常会遇到「用户目录不可写、子进程输出解码失败、临时目录不可写」三类问题。下面每条都在本机（Windows + PowerShell 5.1 + Python 3.12 + Lean 4.36.0 + 锁定的 Mathlib）实测复现过。

### 4.1 PowerShell 写文件带 UTF-8 BOM，Lean 直接报语法错

Windows PowerShell 5.1 的 `Set-Content -Encoding utf8` 会写入 BOM（`EF BB BF`，十进制 `239 187 191`）：

```powershell
Set-Content -Path task.lean -Value "import Mathlib`ntheorem foo : True := trivial" -Encoding utf8
# 前 3 字节 = 239 187 191
```

Lean 会把 BOM 当作非法 token：

```
task.lean:1:0: error: expected token
task.lean:2:0: error: invalid 'import' command, it must be used in the beginning of the file
```

写 `.lean`（以及任何会被 `main_guard.py` 检查的 `.py`/`.yml`）时使用无 BOM 写入：

```powershell
[IO.File]::WriteAllText($path, $text, [Text.UTF8Encoding]::new($false))
# 前 3 字节 = 105 109 112（"imp"）
```

### 4.2 子进程输出按 ANSI 代码页解码 → `UnicodeDecodeError: 'gbk' codec`

中文 Windows 上 `locale.getencoding()` 返回 `cp936`（即使设了 `PYTHONUTF8=1`，`locale.getencoding()` 仍返回 ANSI 代码页）。若用 `subprocess.run(..., text=True)` 捕获 `lean`/`lake` 输出，Python 会用 cp936 解码 UTF-8 字节：

```
UnicodeDecodeError: 'gbk' codec can't decode byte 0xa0 in position 2: illegal multibyte sequence
```

调用侧显式指定编码即可（`goldbach.py` 的 `try_export_local_kproof()` 在近期版本已加 `encoding="utf-8", errors="replace"`；自己写的脚本同样要加）：

```python
subprocess.run([...], text=True, encoding="utf-8", errors="replace")
```

### 4.3 用户目录不可写时，elan / Mathlib 缓存 / gh / 研究台凭证各自要重定向

受限沙箱（例如 DSH 的 workspace-write 模式、AppContainer）会拒绝写 `%USERPROFILE%`、`%LOCALAPPDATA%`、`%APPDATA%`。本机实测到的报错：

```
elan-init.exe: error: could not create bin directory: 'C:\Users\<u>\.elan\bin'
               info: caused by: 拒绝访问。 (os error 5)
lake exe cache get: uncaught exception: permission denied (error code: 13)
                    file: C:\Users\<u>\.cache
```

把所有会写用户目录的工具重定向到工作区内即可：

```powershell
$ws = "D:\work\goldbach-workspace"
$env:ELAN_HOME       = "$ws\.elan"        # elan / lean / lake
$env:XDG_CACHE_HOME  = "$ws\.cache"       # lake exe cache get 的 Mathlib 缓存
$env:XDG_STATE_HOME  = "$ws\.state"       # 研究台贡献凭证 / 租约缓存
$env:GH_CONFIG_DIR   = "$ws\.ghconfig"    # gh 的 hosts.yml
$env:TEMP = "$ws\.tmp"; $env:TMP = "$ws\.tmp"
```

### 4.4 临时目录不可写 → KProof 导出失败，退回慢速队列

`checklemma --export-kproof` 会把 KProof 写到 `tempfile` 默认目录（`%TEMP%`）。沙箱里 `%TEMP%` 不可写时：

```
checker fault: permission denied (error code: 13)
  file: C:\Users\<u>\AppData\Local\Temp\test.kproof
```

`goldbach.py submit` 会因此打印 `checklemma --export-kproof unavailable` 并退回 2 槽慢速队列。把 `TEMP`/`TMP` 指到 workspace 内可写目录后，同一条命令即可正常导出（本机实测：导出产物 1072 字节，并进入 12 槽 Fast-Track、`kernel_verified_at` 立即锁定）。

### 4.5 工具安装与 PATH

- `winget install --id GitHub.cli` 在部分网络下报 `InternetOpenUrl() failed`：改用发布页的便携版 `gh_<version>_windows_amd64.zip`，解压后直接用 `bin\gh.exe`。
- 某些 agent shell 的 `PATH` 里没有 `git`：显式前置 `C:\Program Files\Git\cmd` 与 `%ELAN_HOME%\bin`。
- `git fetch` 可能因代理/网络策略失败（`Failed to connect to github.com:443`），但 `api.github.com` 仍可用；`gh api` 走后者，因此领取任务（`gh api user`）与工具库文件读取不受影响。
