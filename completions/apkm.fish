complete -c apkm -n '__fish_use_subcommand' -f -a 'history moo install reinstall download search update upgrade source info show list versions policy hold unhold showhold cache-info clean file-info contents remove doctor'
complete -c apkm -l help
complete -c apkm -l version
complete -c apkm -l mode -x -a 'adb root auto'
complete -c apkm -l bundletool
complete -c apkm -l serial
complete -c apkm -l json
complete -c apkm -l no-progress
complete -c apkm -l yes
complete -c apkm -l simulate
complete -c apkm -l dry-run
complete -c apkm -l source
complete -c apkm -n '__fish_seen_subcommand_from source' -f -a 'add list remove set-url'
