# APKM 0.5.3 · 软件源迁移 / Repository migration

New base / 新地址：https://villager1314.github.io/apkm/

Only change the URL if your existing configuration uses the old project path. Keep the original key, architecture and signature checks. Run just the section matching your platform. Back up your configuration first.

仅修改旧源地址，保留原密钥、架构及签名设置。先备份配置，按平台选择一段执行。自定义路径请手动修改。

## Debian / Ubuntu

```sh
sudo sed -i 's|https://villager1314\.github\.io/repo/debian/|https://villager1314.github.io/apkm/debian/|g' /etc/apt/sources.list.d/apkm.list
sudo apt update && sudo apt install apkm
```

## Termux

```sh
sed -i 's|https://villager1314\.github\.io/repo/termux/|https://villager1314.github.io/apkm/termux/|g' "$PREFIX/etc/apt/sources.list.d/apkm.list"
apt update && apt install --no-install-recommends apkm
```

## Arch Linux / CachyOS

Keep [apkm] and SigLevel. The next command performs a full system upgrade.
保留 [apkm] 和 SigLevel。下列 pacman 命令会同步升级系统。

```sh
sudo sed -i 's|https://villager1314\.github\.io/repo/arch/|https://villager1314.github.io/apkm/arch/|g' /etc/pacman.conf
sudo pacman -Syu apkm
```

## Optional APK index / 可选 APK 索引

Only for an existing source named personal pointing to the old Android index. Do not change F-Droid URLs.
仅适用于曾添加本站 Android 索引并命名为 personal 的用户。其他名称请替换 personal。F-Droid 用户无需修改。

```sh
apkm source set-url personal https://villager1314.github.io/apkm/android/
apkm update
```
