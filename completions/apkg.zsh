#compdef apkg
local -a commands flags
commands=(install info status list file-info contents remove doctor)
flags=(--help --version --mode --bundletool --serial --json --no-progress --yes --simulate --dry-run)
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
