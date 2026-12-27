function extract --description "Expand or extract bundled & compressed files"
    if not set -q argv[1]
        echo >&2 "Usage: extract FILE..."
        return 1
    end

    set -l result 0
    for file in $argv
        switch "$file"
            case "*.Z"
                uncompress -- "$file"
            case '*'
                ouch decompress --here -- "$file"
        end
        or set result 1
    end
    return $result
end
