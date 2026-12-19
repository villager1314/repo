#compdef apkm
local -a commands flags
commands=(history moo install reinstall download search update upgrade source info show list versions policy hold unhold showhold cache-info clean file-info contents remove doctor)
flags=(--help --version --mode --bundletool --serial --json --no-progress --yes --simulate --dry-run --source)
if [[ $PREFIX == -* ]]; then
  compadd -- "$flags[@]"
elif [[ $words[CURRENT-1] == --mode ]]; then
  compadd adb root auto
elif [[ $words[CURRENT-1] == source ]]; then
  compadd add list remove set-url
elif (( CURRENT == 2 )); then
  compadd -- "$commands[@]"
else
  _files
fi
