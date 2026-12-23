complete -c stark -f
complete -c stark -s h -l help -d 'Show help'

complete -c stark -n __fish_use_subcommand -a update -d 'Update Tack pins and check without activating'
complete -c stark -n '__fish_seen_subcommand_from update' -a '(stark list pins 2>/dev/null)'
complete -c stark -n '__fish_seen_subcommand_from update' -l exclude -r -a '(stark list pins 2>/dev/null)' -d 'Skip a pin or group'
complete -c stark -n __fish_use_subcommand -a build -d 'Build without activating'
complete -c stark -n __fish_use_subcommand -a test -d 'Activate until reboot'
complete -c stark -n __fish_use_subcommand -a boot -d 'Update the system profile and boot menu'
complete -c stark -n __fish_use_subcommand -a switch -d 'Activate and update the system profile and boot menu'
complete -c stark -n __fish_use_subcommand -a check -d 'Check system health and checkout'
complete -c stark -n __fish_use_subcommand -a inspect -d 'Inspect storage'
complete -c stark -n __fish_use_subcommand -a keep -d 'Back up and declare home data for the next boot'
complete -c stark -n __fish_use_subcommand -a list -d 'List system generations or Tack pins'
complete -c stark -n __fish_use_subcommand -a diff -d 'Compare system generations'
complete -c stark -n __fish_use_subcommand -a prune -d 'Keep protected generations and the newest N (minimum and default 5)'

set -l view '__fish_seen_subcommand_from inspect; and test (count (commandline -opc)) -eq 2'
complete -c stark -n "$view" -a root -d 'List ephemeral root files outside /home and /tmp'
complete -c stark -n "$view" -a home -d 'Preview home reset impact'
complete -c stark -n "$view" -a persist -d 'Show mounts, persistent paths and SSH host keys'
complete -c stark -n "$view" -a stale -d 'Report unclaimed paths under /persist'
complete -c stark -n '__fish_seen_subcommand_from inspect; and __fish_seen_subcommand_from root' -l include-saved -d 'Include saved mutable files'

complete -c stark -n '__fish_seen_subcommand_from inspect; and __fish_seen_subcommand_from home' -l filter -r -a 'clears persistent'
complete -c stark -n '__fish_seen_subcommand_from keep' -F -l dry-run -d 'Review without writing'
complete -c stark -n '__fish_seen_subcommand_from keep' -l archive -d 'Retain the pending backup without restoring'
complete -c stark -n '__fish_seen_subcommand_from keep' -l resume -d 'Verify mounts and restore after reboot'

set -l target '__fish_seen_subcommand_from list; and test (count (commandline -opc)) -eq 2'
complete -c stark -n "$target" -a pins -d 'List Tack pins and groups'

function __stark_generations
    set -l args (commandline -opc)
    stark list 2>/dev/null | while read -l number details
        contains -- "$number" $args; or printf '%s\t%s\n' "$number" "$details"
    end
end
complete -c stark -n '__fish_seen_subcommand_from diff; and test (count (commandline -opc)) -lt 4' -a '(__stark_generations)'
