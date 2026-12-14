# 运行手册

## 费用报销单

每次运行会在归档目录里额外生成 `00_芯智辰光费用报销单.xlsx`（一行一个费用类别，合计在 F14）。

改映射或关掉它：`config.json -> reimburseForm`

```json
{
  "enabled": true,
  "company": "芯智辰光",
  "purposeToCategory": { "招待费": "招待费", "杭州市内打车票": "市内交通费" },
  "purposeToOwnership": { "材料费": "研发类费用" }
}
```

`purposeToCategory` 的值**必须落在模板下拉列表里**（模板 B26:B62），随便写会被 Excel 标红。

## 归档后自动标已读

`config.json -> mail.markSeenAfterRun`（默认 `true`）：一趟运行**归档复核通过之后**，
把「已经真的落盘了发票」的邮件标为已读（IMAP `+FLAGS \Seen`）。

- 只标**归档出自发票**的邮件；附件被跳过的邮件不标（否则会以为处理过了）
- 顺序是 归档 → 复核 → 标已读；复核不过就不动邮箱
- `--dry-run` 与 `--replay` 不标
- 标失败只记日志，不影响归档结果
- 本次标了几封，写在 `00_审计摘要.json -> markedSeen`

不想要就把 `markSeenAfterRun` 设成 `false`。

## 日常：每月 20 号

### 自动（推荐，需先注册计划任务）

计划任务「月度发票收集整理」在**每月 20 日 09:00** 触发 `每月整理.cmd --nopause`。

**当前状态（2026-09-29 核实）：已注册**，状态 Ready，下次运行 **2026-10-20 09:00**。
已用 COM 手动触发跑过一次，`LastTaskResult = 0x0`，日志见 `data/logs/20260929.log`。

### 手动

双击 `每月整理.cmd`。窗口会显示全过程，结束时停留等你按键。

### 两个来源一起收

| 来源 | 位置 | 说明 |
|---|---|---|
| 邮箱 | QQ 邮箱 INBOX | 窗口内邮件的发票附件 |
| **微信** | `<微信入站目录>\` | 老板丢进微信对话的票据，由桥接自动落盘 |

微信来源的规则：**只收 `.pdf`**；图片不收（只留痕）；OFD/XML 不收；同内容按 md5 去重；
`.silk` 语音只记计数。窗口按**文件名日期前缀**判定（`2026-10-06_...`），无前缀退回文件修改时间。

看它会收什么、不收什么，跑一次预演最直观：

```bash
python scripts/preview.py --run-date 2026-10-20    # 会逐条打印微信入站目录的"跳过留痕"
```

## 验证时别往磁盘根目录写

想试跑又不碰真实归档时用 `--out-root`，**目标放在工作区内的 `data/_verify/`**：

```bash
python scripts/run_monthly.py --reason... --out-root "data/_verify/试跑1"
```

`data/` 已 gitignore，`cleanup.py` 也能一并清。**不要**写成 `D:\_v1`、`D:\_vA` 这类
磁盘根目录下的临时目录 —— 做几次验证就会在根目录堆一堆 30 MB 的归档副本，还得手工清。
（2026-12-09 实测在 D 盘根堆了 6 个，192 MB。）

## 定期清理（省空间）

```bash
python scripts/cleanup.py                 # 预演，看能省多少
python scripts/cleanup.py --apply         # 真删
```

清的是**能重新生成的**东西：`data/staging/`（每次运行复制进来的附件，默认保留最近 1 次）、
`data/logs/` 里超过 90 天的日志、单测残余、`__pycache__`。

**归档目录、config.json、exclusions.json 永远不会被删。**
注意：删掉 staging 后，`--replay` 要先重新采集一次。

## 跑完之后：复核（必须做）

自动跑出来的归档**不能直接用**。每次运行结束后：

```bash
python scripts/review_run.py list                  # 看哪些还没复核
python scripts/review_run.py show 20261020         # 复核清单（存疑/推断/跳过/金额/差异）
python scripts/review_run.py approve 20261020 --note "核对结论"
```

复核清单五段：存疑项、**推断项（机器推的，重点看）**、跳过项、金额三处一致性、与上一期差异。
确认没问题再 `approve`，摘要里的 `review.status` 会从 `待复核` 变成 `已复核`。

**未复核的归档不得据此报销。**

## 命令一览

```bash
python scripts/run_monthly.py                     # 真实运行（最近一个完整窗口）
python scripts/run_monthly.py --run-date 2026-10-20   # 模拟某次 20 号执行
python scripts/run_monthly.py --dry-run           # 连邮箱算结果，但不落盘
python scripts/run_monthly.py --doctor            # 自检：配置 + 凭据 + 窗口邮件数
python scripts/run_monthly.py --replay data/staging/20260920   # 离线重放，不连邮箱（不含微信来源）
python scripts/run_monthly.py --force             # 覆盖已存在的运行目录（先清空）
python scripts/run_monthly.py --no-wechat         # 本次只收邮箱，不收微信
python scripts/run_monthly.py --wechat-dir "E:\别的目录"   # 临时换微信入站目录
python scripts/run_monthly.py --monthly           # 强制按"每月执行日"归档（名字带总额）
python scripts/run_monthly.py --mid-month         # 强制按"月中"归档（名字不带总额）

python scripts/manage_exclusions.py list                                      # 排除清单
python scripts/manage_exclusions.py add <发票号码> --reason "交由他人报销"      # 排除某张票
python scripts/manage_exclusions.py remove <发票号码>

python scripts/preview.py --run-date 2026-10-20   # 预演：打印明细表 + 行程聚类，不写盘
python scripts/preview.py --replay data/staging/20260920

python scripts/check_all.py                       # 验证基线（7 项）
python scripts/check_privacy.py                   # 只看隐私闸门
python scripts/verify_archive.py "<归档根目录>\20260920月度发票归集(9372.25)"   # 复核某份归档是否自洽
powershell -ExecutionPolicy Bypass -File scripts/check_task.ps1   # 只看计划任务状态
```

## 按预约报销单合并打印件

月度归档完成后，你会把发票分配到各张预约单下（`03_已至报销单\预约号-xxxxx…\`）。
要打印时，把每张预约单名下的发票与行程单各合并成一份 PDF：

```bash
# 先看会合并什么（不写盘）
python scripts/merge_reimbursement.py "<…\03_已至报销单>" --each-subfolder --dry-run

# 真合并
python scripts/merge_reimbursement.py "<…\03_已至报销单>" --each-subfolder
```

- 输出到 `<03_已至报销单>\_打印用合并PDF\`，命名 `{预约号}_{金额}_发票与行程单.pdf`
- **预约单本身不会被合并进去**（它是要跟附件一起交的另一份文件）；用 `--exclude 前缀` 可以再排除别的
- 排序按文件名开头的三位序号，所以每张发票后面紧跟着它自己的行程单
- 每份源文件加一个书签；合并后校验页数 = 各源文件页数之和，对不上就报错且不留半成品

## 归档目录命名与执行日合并

| 什么时候跑 | 目录名 | 说明 |
|---|---|---|
| 月中（运行日 < 20） | `{运行日}月度发票归集` | 不带总额 —— 这个月后面还会进票 |
| 每月执行日（运行日 ≥ 20） | `{运行日}月度发票归集({计入总额})` | 总额已确定 |

每次运行结束都会清理**冗余目录**：判据不是"采集窗口相等"，而是"**旧目录里的每张发票都能在
新目录里按发票号码找到**"。（偶发补档天然用窄窗口，跟月度窗口永远对不上，用窗口当判据必然漏。）

三道保险，任何一条命中就不删：

1. 旧目录里有工具不会生成的东西 —— 说明手工加工过（如 `03_已至报销单`）
2. 旧目录 `review.status = 已复核` —— 人签过字，不自动清
3. 旧目录有票在新目录里找不到 —— 删了会丢票

不想要这个行为就在 `config.json` 里把 `archive.consolidateRedundant` 设为 `false`。

## 某张票不该计入

```bash
python scripts/manage_exclusions.py add 22988063760837213771 --reason "交由他人报销" --note "..."
```

用于：作废/开错的票、已交由他人报销的票、月中已经报销过、月末不重复计入的票。

**只排除，不删源文件**；理由是必填项；每次运行都会写进 `00_审计摘要.json -> skipped.excludedByNumber`
（含金额、原因、备注、来源路径）。

## 自动化（已启用）

注册 / 改时间 / 删除：

```powershell
cd "<工具根目录>"
powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1                  # 每月 20 日 09:00
powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1 -DayOfMonth 25 -At 09:30
powershell -ExecutionPolicy Bypass -File scripts\register_task.ps1 -Unregister
```

确认状态（状态、触发日、动作、下次运行，任一不对就返回非零）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\check_task.ps1
```

> **为什么脚本里用 COM 而不是 `Register-ScheduledTask`**：本机 `ScheduledTasks` 模块的写入路径
> 一律返回 `Unspecified error (0x80004005)`，`schtasks.exe /create` 直接被拒绝启动，
> `New-ScheduledTaskTrigger` 又没有 `-Monthly`。细节与证据见 `docs/环境坑位.md` 环境坑位 13–16。
>
> 另外：**注册后第一次想验证它真的能跑**，别在 DSH 工具调用里触发后马上返回——
> 调用结束会清掉该调用期间启动的进程树，任务会跑一半被杀（`docs/环境坑位.md` 环境坑位 17）。

## 排障

| 症状 | 根因 | 处理 |
|---|---|---|
| `[失败] 运行目录已存在且非空` | 幂等闸门生效，该月已经跑过 | 确认要重建才加 `--force`；否则直接看已有目录 |
| `未能解析邮箱凭据` | DSH 里的 qqmail 配置丢失或没填授权码 | 用 dsh-qqmail 插件重新 `qqmail_config`（email + 16 位授权码） |
| `IMAP 连接: [失败]` | 网络、授权码失效、或 QQ 关闭了 IMAP 服务 | 先 `--doctor`；确认邮箱网页版「设置→账号→IMAP/SMTP服务」已开启 |
| 窗口内邮件数明显偏大（几千封） | IMAP 日期条件被服务器忽略 | 检查 `mailfetch.search_uids` 是否被改成了带括号的条件 |
| 某张发票进了存疑 | 见 `00_审计摘要.json -> 存疑原因` 与 Excel 黄行 | 人工核对后手动搬到对应分类目录 |
| 中文在控制台里是乱码 | 控制台代码页不是 UTF-8 | 用 `每月整理.cmd`（内部已 `chcp 65001`），别直接 `python` 双击 |
| 合并 PDF 页数校验失败 | 源 PDF 损坏 | 看报错里指出的文件，重新从邮箱取一次 |

## 日志与暂存

| 路径 | 内容 | 会不会进 git |
|---|---|---|
| `data/logs/{YYYYMMDD}.log` | 每次运行的完整输出 | 不会（已 gitignore） |
| `data/staging/{YYYYMMDD}/` | 抓下来的附件 + `manifest.json` | 不会 |
| `data/_test_tmp/` | 单测临时目录 | 不会 |
| `D:\...\发票报销\归档\` | 归档产物（唯一真实副本） | 不在仓库内 |

暂存可以随时删；删掉之后 `--replay` 就不可用（要重新连邮箱采集）。

## 还原与回滚

- **某次运行生成错了**：直接删掉那个运行目录（一个目录 = 一次运行，自包含）。
- **代码改坏了**：`git tag -n1` 看回滚点，`git checkout <tag>` 只读查看，`git revert` 或 `git reset` 回退。
- **误删归档**：归档唯一的副本就在归档目录，没有第二份；删前先复制到别处。
