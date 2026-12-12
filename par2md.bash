# bash completion for par2md

_par2md()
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
		COMPREPLY=($(compgen -W '--toc-offset --nested --indented --output --checked --verbose --quiet --help --version' -- "$cur"))
		return
	fi

	_filedir
}

complete -F _par2md par2md
