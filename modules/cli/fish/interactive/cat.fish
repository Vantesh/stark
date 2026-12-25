function cat --wraps=cat
    if isatty stdout; and command -sq bat; and test (count $argv) -eq 1; and not string match -q -- '-*' "$argv[1]"; and test -f "$argv[1]"
        command bat -- "$argv[1]"
    else
        command cat $argv
    end
end
