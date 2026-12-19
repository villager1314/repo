_apkm() {
    local cur="${COMP_WORDS[COMP_CWORD]}" words=''
    case "${COMP_WORDS[COMP_CWORD-1]}" in
        --mode) words="adb root auto" ;;
        source) words="add list remove set-url" ;;
        *)
            if [[ $cur == -* ]]; then words="--help --version --mode --bundletool --serial --json --no-progress --yes --simulate --dry-run --source"
            elif [[ $COMP_CWORD == 1 ]]; then words="history moo install reinstall download search update upgrade source info show list versions policy hold unhold showhold cache-info clean file-info contents remove doctor"
            else return 0; fi ;;
    esac
    mapfile -t COMPREPLY < <(compgen -W "$words" -- "$cur")
}
complete -o default -F _apkm apkm
