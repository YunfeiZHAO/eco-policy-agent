#!/bin/bash
# Bash completion for eco-policy-agent CLI

_eco_policy_agent_completions() {
    local cur prev words
    
    cur="${COMP_WORDS[COMP_CWORD]}"
    prev="${COMP_WORDS[COMP_CWORD-1]}"
    words="${COMP_WORDS[@]}"
    
    case "${prev}" in
        index)
            COMPREPLY=($(compgen -f -- "${cur}"))
            ;;
        query)
            COMPREPLY=("trade provisions" "customs procedures" "dispute resolution")
            ;;
        serve)
            COMPREPLY=("--port" "--host" "--reload")
            ;;
        *)
            COMPREPLY=("index" "query" "status" "health" "metrics" "analyze" "clean" "serve" "webui" "config")
            ;;
    esac
    
    return 0
}

complete -F _eco_policy_agent_completions eco-policy-agent
complete -F _eco_policy_agent_completions python -m eco_policy_agent.cli_enhanced
