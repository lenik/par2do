# bash completion for par2do

_par2do()
{
	local cur prev words cword
	_init_completion || return

	case $prev in
		-t|--toc-offset|-o|--output)
			if [[ $prev == -o || $prev == --output ]]; then
				_filedir
			fi
			return
			;;
	esac

	if [[ $cur == -* ]]; then
		COMPREPLY=($(compgen -W '--toc-offset --nested --indented --output --print --print-preview --generic --sans --serif --monospace --margin --font-size --font-weight --checked --verbose --quiet --help --version' -- "$cur"))
		return
	fi

	_filedir
}

complete -F _par2do par2do
