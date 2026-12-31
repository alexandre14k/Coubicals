# run.sh

# dont touch this file

main() {
    python3 -B "run.py"
}

if [ -t 0 ]; then
    main "$@"
else
    title="$(basename $(pwd))"
    xfce4-terminal\
        --title="$title"\
        -e "bash -c '$0 $@; exec bash'"
fi
