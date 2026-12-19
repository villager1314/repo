# F-Droid 源（apkm 0.3.0）

Debian、Arch 和 Termux 使用相同命令：

```sh
apkm source add fdroid https://f-droid.org/repo --type fdroid
apkm search termux
apkm info com.termux
apkm install com.termux
```

已有自建 APK 源可以保留。应用名使用 Android 包名。无需把 F-Droid APK 上传到 GitHub Pages。

只下载、不连接设备：

```sh
apkm install --download-only --output-dir ./apks com.termux
```

下载模式选最新稳定 APK；存在多个架构时，未连接设备不能保证适合你的手机。安装模式按设备 API、ABI 和必需功能检查，允许选择兼容的旧稳定版本；F-Droid 源适配器仍选择独立 APK；本地 APKM/APKS/XAPK 归档安装见 [ARCHIVES.md](https://github.com/villager1314/repo/blob/main/docs/ARCHIVES.md)。

验证官方 `index-v1.json.asc` 的 GPG 签名，再检查每个 APK 的大小和 SHA256。内置官方公钥指纹为 `37D2C98789D8311948394E3E41E7044E1DBA2E89`，来源： https://f-droid.org/docs/Release_Channels_and_Signing_Keys/ 。时间戳倒退或签名失败时拒绝替换缓存。首次添加源及 `apkm update` 会下载并验证完整索引，约 64 MB；当前尚未实现增量更新。搜索、详情及安装使用本地已验证索引。旧版缓存可以沿用，更新时间会显示在输出中。

清华与南阳理工镜像可复用内置官方公钥。已有源原地切换示例：

```sh
apkm source set-url fdroid https://mirrors.tuna.tsinghua.edu.cn/fdroid/repo
```

切换成功后保留源名及回退检查，不另存重复源。只刷新单个源可用 `apkm update fdroid`。

其他第三方 F-Droid 格式源须提供事先可信的二进制 GPG 公钥环：

```sh
apkm source add other https://example.org/fdroid/repo --type fdroid --keyring ./trusted.gpg
```

第三方源必须提供 `index-v1.json` 和 `.asc`；仅提供签名 JAR 的源暂不支持。不要仅凭下载地址信任第三方公钥。

无 root 用已授权 ADB（Termux 可用无线调试）；安卓宿主有 root 可指定 `apkm --mode root install 包名`。安装进度沿用实际下载字节和 Android 返回状态。

## 安装后自动清理（0.3.1）

`apkm install` 和 `apkm upgrade` 在安装成功、核对已安装版本后自动删除对应下载 APK。失败或版本核对不通过时保留文件；`--download-only` 始终保留。需要留存成功安装的文件，可用：

```sh
apkm install --keep-apk org.fdroid.fdroid
apkm upgrade --keep-apk
```

清理失败会单独报告，不把已成功安装的应用误报为失败。`apkg install 本地文件.apk` 的用户提供文件保持原样。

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
