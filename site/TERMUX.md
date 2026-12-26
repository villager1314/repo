# 在 Termux 中使用 APKM / APKG

[旧版软件源迁移指南](MIGRATION.md)

为标准 `com.termux` 安装提供专用包，路径为 `/data/data/com.termux/files/usr`。
Python 纯脚本包，Architecture: all；目标为 aarch64 和 x86_64 Termux。
没有在真实 Termux 设备上测试，欢迎先试 doctor 和本地 APK 安装。
不要把 Debian 的软件源加入原生 Termux；Termux 使用自己的 Python 和 ADB 包。
Termux 内的 Debian/Ubuntu PRoot 则继续使用对应的 Debian 包。

## 安装

在原生 Termux 中运行，无需 sudo：

```sh
pkg update
pkg install curl gpgv
mkdir -p "$PREFIX/share/keyrings" "$PREFIX/etc/apt/sources.list.d"
curl -fL https://villager1314.github.io/apkm/keys/apkm.gpg -o "$PREFIX/share/keyrings/apkm.gpg"
```

通过可信渠道核对公钥指纹：

```text
C198FBB87F5D87047E86DD24995549BDF64D01F9
```

如需在设备上显示下载公钥的指纹，可安装 gnupg 后运行：

```sh
pkg install gnupg
gpg --show-keys --with-fingerprint "$PREFIX/share/keyrings/apkm.gpg"
```

添加专用源并安装：

```sh
printf 'deb [signed-by=%s/share/keyrings/apkm.gpg] https://villager1314.github.io/apkm/termux/ ./\n' "$PREFIX" > "$PREFIX/etc/apt/sources.list.d/apkm.list"
apt update
apt install --no-install-recommends apkm
```

安装包会自动依赖 `python`、`android-tools`、`gpgv`。
需要手册时安装 `man`：`pkg install man`。

## 添加 APK 软件源

```sh
apkm source add personal https://villager1314.github.io/apkm/android/ --keyring "$PREFIX/share/apkm-keyring.gpg"
apkm update
apkm --help
apkg --help
man apkm
```

初始 APK 源为空；添加自己的 APK 后才能按软件名安装。
已有 APK 文件可以直接安装。

## 使用 F-Droid 官方 APK 源（apkm 0.2.0 起）

先安装或升级管理工具：

```sh
apt update
apt install --no-install-recommends apkm
apkm --version
```

确认版本至少为 0.2.0，然后添加 F-Droid 官方源：

```sh
apkm source add fdroid https://f-droid.org/repo --type fdroid
apkm search fdroid
apkm info org.fdroid.fdroid
```

官方源使用包内自带的可信公钥，无需额外指定 `--keyring`。
添加源或执行 `apkm update` 时下载并验证索引，约 64 MB。
0.3.0 起，搜索、查询和安装读取本地已验证索引，不再重复下载。
旧版 0.2.0 已下载的索引可直接沿用，升级后无需重新添加源。
APK 直接从 F-Droid 下载，无需上传到自己的 GitHub Pages。
自建 APK 源可以同时保留；软件名使用 Android 包名。

只下载 APK，不需要 root 或 ADB：

```sh
apkm install --download-only --output-dir "$HOME/apks" org.fdroid.fdroid
```

直接安装需要以下任一后端。无 root 时先按下一节配对并连接无线 ADB：

```sh
apkm install org.fdroid.fdroid
```

已有安卓宿主 root 时：

```sh
apkm --mode root install org.fdroid.fdroid
```

安装模式按设备 API 和 ABI 选择稳定版本，并检查必需设备功能。
仅下载模式未连接设备，不能保证所选架构适合你的手机。
工具先验证索引 GPG 签名，再核对 APK 大小和 SHA256；Android 负责安装及更新签名兼容性检查。
第三方源和当前限制见 [F-Droid 说明](https://github.com/villager1314/apkm/blob/main/docs/FDROID.md)。

## 镜像与缓存（apkm 0.3.0）

已有源可以原地切换到清华镜像，不用另建同名应用来源：

```sh
apkm source set-url fdroid https://mirrors.tuna.tsinghua.edu.cn/fdroid/repo
```

将 `fdroid` 替换为 `apkm source list` 中实际的源名。
该命令下载并验证镜像索引，保留原有可信公钥和索引版本回退检查。
镜像暂未同步到已有索引版本时会拒绝切换，稍后再试。
若之前同时配置了 `fdroid` 和 `fdroid-tuna`，保留镜像后可执行 `apkm source remove fdroid`，删除其配置和缓存。

首次添加清华镜像也可直接使用内置官方公钥：

```sh
apkm source add fdroid-tuna https://mirrors.tuna.tsinghua.edu.cn/fdroid/repo --type fdroid
```

定期手动更新，随后可连续离线搜索和查询：

```sh
apkm update
apkm search termux
apkm info com.termux
```

也可 `apkm update fdroid-tuna` 只刷新指定源。没有缓存会提示先 update。
同一源每次覆盖旧缓存，不保留重复的历史索引；0.3.0 也会校验并复用相同 APK 下载。
查看索引与 APK 缓存占用：

```sh
du -sh "${XDG_CONFIG_HOME:-$HOME/.config}/apkm/indexes"
du -sh "${XDG_CACHE_HOME:-$HOME/.cache}/apkm/apks"
```

## 安装依赖与验签故障

Python 在 Termux 中推荐 pip，pip 又推荐 clang 等编译工具。
APKM 仅需 Python 标准库；使用 `apt install --no-install-recommends apkm` 可跳过推荐的开发工具。
需要的 Python、android-tools、gpgv 及其运行库仍会安装，无须整体 full-upgrade。

若出现 `gpgv: Fatal: libgcrypt is too old`，是本机 gpgv 和运行库版本不匹配，两个软件源都会受影响。
先尝试从已有索引升级相关库：

```sh
apt install --only-upgrade libgcrypt libgpg-error
gpgv --version
apt update
apt install --no-install-recommends apkm
```

如果旧索引没有可用的新版库，需要从 Termux 官方源获取匹配当前架构的 libgcrypt 包并验证后安装，再恢复 apt update；不要关闭签名校验。没有必要因此执行 full-upgrade。

## 无 root：通过无线 ADB 安装

安卓 11 或更高版本开启开发者选项中的无线调试。
先打开“使用配对码配对设备”，将设备显示的地址和端口代入：

```sh
adb pair IP:配对端口
adb connect IP:调试端口
adb devices
apkm doctor
apkg install "$HOME/软件.apk"
apkm install 软件名
```

配对码在终端交互输入，不写入 apkm 配置。
配对端口和调试连接端口不同，可能随无线调试开关变化。
部分设备可使用 127.0.0.1；优先采用设备无线调试页显示的 IP 地址。
存在多个 ADB 目标时在命令前加 `--serial IP:调试端口`。
在无 root 的 Termux 内直接执行 pm 通常没有安装权限，不能替代 ADB 授权。
安卓 11 以下可使用由电脑先启用的 TCP ADB 或宿主 root；本工具不自动开放端口。

## 有安卓宿主 root

```sh
apkg --mode root install "$HOME/软件.apk"
apkm --mode root install 软件名
```

首次使用 su 可能需要在 root 管理器中授权。
root 模式检查 su 是否得到安卓 uid=0，并通过 stdin 传 APK 给宿主 pm，
避免 Android 安装服务无法读取 Termux 私有文件的路径。
Linux/PRoot 的 root 不等于安卓 root；不能仅因提示符为 # 就判定有权限。

## 本地下载的 APK

Termux 私有目录下的文件可直接使用。下载目录访问若被拒绝，
按需执行 `termux-setup-storage` 并授权，再使用 `~/storage/downloads/软件.apk`。
无需为了软件源或 $HOME 下的 APK 申请共享存储权限。

## 构建

维护端：

```sh
python3 scripts/build_termux.py --key FINGERPRINT
```

或在没有 gpg-agent 的构建环境使用 PGPy：

```sh
python3 scripts/build_termux.py --private-key /私密路径/repository-private.asc
```

只发布 site/；私钥不能提交。Termux 包和 Debian 包名字相同，路径、依赖不同，
只能安装适用于当前环境的那一份。暂不支持更改包名或 PREFIX 的 Termux 分支。

## 安装后自动清理（0.3.1）

`apkm install` 和 `apkm upgrade` 在安装成功、核对已安装版本后自动删除对应下载 APK。失败或版本核对不通过时保留文件；`--download-only` 始终保留。需要留存成功安装的文件，可用：

```sh
apkm install --keep-apk org.fdroid.fdroid
apkm upgrade --keep-apk
```

清理失败会单独报告，不把已成功安装的应用误报为失败。`apkg install 本地文件.apk` 的用户提供文件保持原样。

## 卸载与英文帮助（0.3.3）

```sh
apkm --yes remove com.example.app
LANG=C apkm --help
LANG=C apkg remove --help
man apkm
man apkg
```

卸载使用安卓包名，通常删除应用数据，不需要更新索引；交互模式不加 --yes 会询问确认。英文 man 已包含卸载说明。help 在 zh 语言环境显示中文，其余显示英文，运行日志随语言环境切换。

## APKM / APKS / XAPK（0.4.0）

```sh
apt update
apt install --no-install-recommends apkm
apkg install "$HOME/应用.apkm"
apkg install "$HOME/应用.apks"
apkg --mode root install "$HOME/应用.xapk"
```

仍需已授权的 ADB 或真正的安卓宿主 root。OBB 不部署；临时文件自动清理、原始归档保留。单套拆分包和 universal APKS 可用；多设备变体需要 --bundletool JAR 与 Java。详见 [归档说明](https://github.com/villager1314/apkm/blob/main/docs/ARCHIVES.md)。安装前会解压归档中的 APK，需要足够临时空间；不添加 Java 或 Python 第三方依赖。

0.4.1 起默认 ADB：`apkg install 路径` 和 `apkm install 软件名` 可省略 `--mode adb`。root 仍使用 `--mode root`；`--mode auto` 可显式启用自动回退。

## 0.5.0 常用命令

```sh
apkm show com.example.app
apkm list --upgradable
apkm download com.example.app
apkm reinstall com.example.app
apkm install "$HOME/应用.apkm"
apkg -i "$HOME/应用.apk"
apkg -I "$HOME/应用.apkm"
apkm cache-info
apkm clean --simulate
```

常用全局参数支持后置。多变体 APKS 可显式使用 --bundletool JAR，但 Java/JAR 不会默认安装；不要因此拉入不需要的大依赖。[完整命令](https://github.com/villager1314/apkm/blob/main/docs/COMMANDS.md) · [四步核对](https://github.com/villager1314/apkm/blob/main/docs/FOUR-STEPS.md)。

## 应用名称检索（0.5.1）

升级后先运行一次 `apkm update`，补齐多语言元数据。搜索覆盖索引中的各语言名称、简介和描述；`--names-only` 仅查源内名称、安卓包名和显示名称，`--exact` 匹配完整名称。安装、下载、重装、指定应用升级及详情/版本查询支持唯一的完整显示名称，例如 `apkm install "应用名称"`。含空格的名称需要引号。完整名称和包名一起检查歧义；重名时列出候选并停止，不连接设备或下载，改用准确名称/包名及必要的 `--source`。不做模糊名称自动安装或自动翻译。卸载名称规则维持原有行为。

## 0.5.2：搜索、安装确认与历史

升级后运行一次 `apkm update`。F-Droid 的旧 JSON 缓存在刷新成功后换成 SQLite，多语言介绍按应用保存，搜索时只解析命中的候选条目。自建源仍使用 JSON。默认按完整名称、前缀、名称包含、内容匹配排序。界面跟随语言环境，中文缺失时回退到可用名称。

```sh
apkm search Termux
apkm policy Termux
apkm install com.termux --source fdroid -s
apkm install com.termux --source fdroid
apkm history --limit 10
```

多源可以并存；名称或包名冲突时用 `--source` 和准确包名消歧。批量升级遇到冲突时停止，请分源升级。源安装、重装和升级先展示整批计划与总大小（含缓存）；非交互或 JSON 模式有实际安装时需 `-y`。仅下载、本地文件安装不要求此确认。逐个安装，失败不回滚。按设备 API、ABI 和功能筛选版本；安装前核对包名及版本，安装后复核版本。

网络中断后重新运行同一命令可续传，服务器不支持时重新下载。每个文件最多尝试三次，完成后校验完整 SHA256。`clean` 也会清除默认缓存内受管理的续传文件。相同配置目录内并发写操作遇忙退出。历史只记录此版本起成功的安装、更新和卸载，保存在 `$XDG_CONFIG_HOME/apkm/history.jsonl`（默认 `~/.config/apkm/history.jsonl`），不记录设备序列号、下载地址和本地文件路径。软件包附带 Bash、Zsh 和 Fish 的命令及常用选项补全，需启用对应 Shell 的补全机制。
