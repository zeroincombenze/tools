#! /bin/bash
# -*- coding: utf-8 -*-
# Settle the repositories of the Odoo roots by policy: odoo, OCA, zeroincombenze, others
# It is made to replicate the development configuration on a production host.
# Default is dry run: nothing is changed without -x
#
# To add an action, append a line to run_actions()

THIS=$(basename "$0")
VERSION="0.1.0"
export GIT_TERMINAL_PROMPT=0

usage() {
    cat <<EOT
Usage: $THIS [-h][-V][-f][-r][-x][-y][-d DB][-B DIR][-C DIR] ODOO_ROOT ...

  ODOO_ROOT     Odoo root directories, i.e. ~/odoo10 or ~/10.0 (at least one)
  -f            force replacement even if the current repository has unsaved work:
                unpushed commits, stashes, uncommitted files (kept only in backup)
  -r, --rename-modules
                after the repositories, rename the Odoo modules: add the
                section [steady_migration] to the configuration files of ODOO_ROOT,
                ask for the databases and run rename_odoo_module -c CONF -d DB
                Odoo must be stopped; backup the databases before
  -d DB         databases for rename_odoo_module (comma separated), instead of asking;
                it requires -r and just one ODOO_ROOT
  -x            execute; without -x it is a dry run and nothing is changed
  -y            do not ask for confirmation (it still asks if modules get lost)
  -B DIR        backup directory (default: ~/tmp/settle_oca_repos_DATE_TIME)
  -C DIR        directory of Odoo configuration files (default: /etc/odoo)
  -V            show version
  -h            show this help

Exit code: 0 everything is right, 1 usage error, 2 some repository was skipped
EOT
}

# ---------------------------------------------------------------- actions

run_actions() {
    # $1=odoo_root $2=branch
    replace_repo "$1" "$2" web
    replace_repo "$1" "$2" account-analytic
    replace_repo "$1" "$2" account-budgeting
    replace_repo "$1" "$2" account-reconcile
    replace_repo "$1" "$2" webkit-tools
    replace_repo "$1" "$2" manufacture
    # replace_repo "$1" "$2" stock-logistics-workflow
    replace_repo "$1" "$2" reporting-engine
    replace_repo "$1" "$2" account-closing
    replace_repo "$1" "$2" account-consolidation
    replace_repo "$1" "$2" account-fiscal-rule
    replace_repo "$1" "$2" apps-store
    replace_repo "$1" "$2" brand
    replace_repo "$1" "$2" business-requirement
    replace_repo "$1" "$2" calendar
    replace_repo "$1" "$2" community-data-files
    replace_repo "$1" "$2" cim
    replace_repo "$1" "$2" credit-control
    replace_repo "$1" "$2" currency
    replace_repo "$1" "$2" data-protection
    replace_repo "$1" "$2" ddmrp
    replace_repo "$1" "$2" dms
    replace_repo "$1" "$2" donation
    replace_repo "$1" "$2" e-commerce
    replace_repo "$1" "$2" e-learning
    replace_repo "$1" "$2" edi
    replace_repo "$1" "$2" edi-framework
    replace_repo "$1" "$2" event
    replace_repo "$1" "$2" geospatial
    replace_repo "$1" "$2" helpdesk
    replace_repo "$1" "$2" hr
    replace_repo "$1" "$2" infrastructure
    replace_repo "$1" "$2" iot
    replace_repo "$1" "$2" knowledge
    replace_repo "$1" "$2" maintenance
    replace_repo "$1" "$2" manufacture-reporting
    replace_repo "$1" "$2" margin-analysis
    replace_repo "$1" "$2" mis-builder
    replace_repo "$1" "$2" mis-builder-contrib
    replace_repo "$1" "$2" multi-company
    replace_repo "$1" "$2" product-attribute
    replace_repo "$1" "$2" product-kitting
    replace_repo "$1" "$2" product-pack
    replace_repo "$1" "$2" product-variant
    replace_repo "$1" "$2" project-reporting
    replace_repo "$1" "$2" purchase-reporting
    replace_repo "$1" "$2" queue
    replace_repo "$1" "$2" report-print-send
    replace_repo "$1" "$2" sale-financial
    replace_repo "$1" "$2" sale-reporting
    replace_repo "$1" "$2" search-engine
    replace_repo "$1" "$2" server-auth
    replace_repo "$1" "$2" server-backend
    replace_repo "$1" "$2" server-brand
    replace_repo "$1" "$2" server-env
    replace_repo "$1" "$2" server-tools
    replace_repo "$1" "$2" server-ux
    replace_repo "$1" "$2" social
    replace_repo "$1" "$2" stock-logistics-barcode
    replace_repo "$1" "$2" stock-logistics-reporting
    replace_repo "$1" "$2" stock-logistics-tracking
    replace_repo "$1" "$2" stock-logistics-transport
    replace_repo "$1" "$2" stock-logistics-warehouse
    replace_repo "$1" "$2" storage
    replace_repo "$1" "$2" timesheet
    replace_repo "$1" "$2" webhook
    replace_repo "$1" "$2" website
    replace_repo "$1" "$2" wms
    replace_repo "$1" "$2" mgmtsystem management-system
    # Until Odoo 11.0 the current partner-contact repository is kept
    [[ ${2%%.*} -ge 12 ]] && replace_repo "$1" "$2" partner-contact
    rename_repo "$1" web_help web-help
}

# Modules to rename with -r: (old, new), more couples separated by comma
MODULE_RENAME="(l10n_it_fiscal, l10n_it_coa)"

# ---------------------------------------------------------------- library

RED="\e[31m"; GREEN="\e[32m"; YELLOW="\e[33m"; CLR="\e[0m"
msg() { echo -e "    $*"; }
skip() { echo -e "    ${RED}SKIPPED: $*${CLR}"; ctr_skip=$((ctr_skip + 1)); }

confirm() {
    local ans
    # Without a terminal the answer is always no
    { true </dev/tty; } 2>/dev/null || return 1
    echo -n "    $1 [y/N]? "
    read -r ans </dev/tty || return 1
    [[ $ans == "y" || $ans == "Y" ]]
}

git_org() {
    # Organization in https://github.com/ORG/REPO.git or git@github.com:ORG/REPO.git
    git -C "$1" config --get remote.origin.url | tr ":" "/" | awk -F/ '{print $(NF-1)}'
}

branch_of_root() {
    # /home/odoo/odoo10 -> 10.0    /home/odoo/12.0 -> 12.0
    [[ $(basename "$1") =~ ^(odoo)?([0-9]+)(\.0)?$ ]] && echo "${BASH_REMATCH[2]}.0"
}

compare_modules() {
    # Compare the modules of 2 copies of a repository: $1=root $2=repo $3=old $4=new
    # It prints lines: "lost NAME", "found NAME REPO", "update NAME", "pylib NAME"
    python3 -I - "$@" <<'EOP'
import ast
import os
import sys

root, repo, old, new = sys.argv[1:5]


def modules(path):
    res = {}
    for name in sorted(os.listdir(path)):
        for fn in ("__manifest__.py", "__openerp__.py"):
            ffn = os.path.join(path, name, fn)
            if not os.path.isfile(ffn):
                continue
            try:
                with open(ffn, "rb") as fd:
                    man = ast.literal_eval(fd.read().decode("utf-8", "replace"))
            except (SyntaxError, ValueError):
                print("unread %s" % ffn)
                man = {}
            if man.get("installable", True):
                res[name] = man
            break
    return res


def pylibs(mods):
    return {
        lib
        for man in mods.values()
        for lib in (man.get("external_dependencies") or {}).get("python", [])
    }


m_old, m_new = modules(old), modules(new)
others = {}
for name in sorted(os.listdir(root)):
    path = os.path.join(root, name)
    if name != repo and not name.startswith(".") and os.path.exists(path + "/.git"):
        for mod in modules(path):
            others.setdefault(mod, name)
for mod in sorted(set(m_old) - set(m_new)):
    print("found %s %s" % (mod, others[mod]) if mod in others else "lost %s" % mod)
for mod in sorted(set(m_old) & set(m_new)):
    if m_old[mod].get("version") != m_new[mod].get("version"):
        print("update %s" % mod)
for lib in sorted(pylibs(m_new) - pylibs(m_old)):
    print("pylib %s" % lib)
EOP
}

unsaved_work() {
    # Print what would be lost replacing the repository $1
    local n
    n=$(git -C "$1" status --porcelain 2>/dev/null | wc -l)
    [[ $n -gt 0 ]] && echo -n "$n uncommitted files; "
    n=$(git -C "$1" stash list 2>/dev/null | wc -l)
    [[ $n -gt 0 ]] && echo -n "$n stashes; "
    n=$(git -C "$1" log --oneline HEAD --branches --not --remotes 2>/dev/null | wc -l)
    [[ $n -gt 0 ]] && echo -n "$n unpushed commits; "
}

conf_new_path() {
    # Print the configuration file $1 with path /$2/$3 changed to /$2/$4
    # A path repeated in addons_path after the change is removed
    python3 -I - "$@" <<'EOP'
import io
import re
import sys

conf, base, old, new = sys.argv[1:5]
regex = re.compile(r"(/%s)/%s(?=[,/\s]|$)" % (re.escape(base), re.escape(old)))
with io.open(conf, encoding="utf-8", newline="") as fd:
    lines = fd.read().splitlines(True)
for ix, ln in enumerate(lines):
    if ln.startswith(("#", ";")) or not regex.search(ln):
        continue
    ln = regex.sub(lambda m: "%s/%s" % (m.group(1), new), ln)
    match = re.match(r"(addons_path\s*[=:]\s*)(.*?)(\s*)$", ln, re.S)
    if match:
        paths = []
        for path in match.group(2).split(","):
            if path.strip() not in [x.strip() for x in paths]:
                paths.append(path)
        ln = match.group(1) + ",".join(paths) + match.group(3)
    lines[ix] = ln
with io.open(sys.stdout.fileno(), "w", encoding="utf-8", newline="") as fd:
    fd.write("".join(lines))
EOP
}

replace_repo() {
    # Replace a zeroincombenze repository by the OCA one:
    # $1=root $2=branch $3=repo [$4=OCA name, if different]
    # With $4 the configuration files are updated too; if the OCA repository is
    # already present, it is kept and the zeroincombenze one is just removed
    local root="$1" branch="$2" repo="$3" new="${4:-$3}"
    local cur="$root/$repo" dst="$root/$new" url="https://github.com/OCA/$new.git"
    local org x f re report lost libs lib py depth="" have=0 src confs=() cbak
    [[ $new == "$repo" ]] && x="$repo" || x="$repo -> OCA $new"
    echo -e "  ${YELLOW}$x${CLR}"
    [[ ! -e $cur ]] && msg "not present, nothing to do" && return
    [[ -L $cur ]] && skip "$cur is a symbolic link" && return
    [[ ! -d $cur/.git ]] && skip "$cur is not a git repository" && return
    org=$(git_org "$cur")
    [[ $org == "OCA" ]] && msg "${GREEN}already OCA${CLR}" && return
    [[ $org != "zeroincombenze" ]] && skip "owned by '$org'" && return
    [[ ! -O $cur ]] && skip "$cur is not owned by user $(id -un)" && return
    x=$(git -C "$cur" branch --show-current)
    [[ $x != "$branch" ]] && skip "current branch is '$x' instead of $branch" && return
    x=$(unsaved_work "$cur")
    if [[ -n $x ]]; then
        [[ $FORCE -eq 0 ]] && skip "there is unsaved work: ${x%; } (use -f)" && return
        msg "${YELLOW}unsaved work kept only in backup: ${x%; }${CLR}"
    fi
    if [[ $new != "$repo" ]]; then
        if [[ -e $dst || -L $dst ]]; then
            [[ -L $dst || ! -d $dst/.git ]] && skip "$dst is not a git repository" && return
            org=$(git_org "$dst")
            [[ $org != "OCA" ]] && skip "$dst is owned by '$org'" && return
            x=$(git -C "$dst" branch --show-current)
            [[ $x != "$branch" ]] && skip "$dst is on branch '$x'" && return
            have=1
            msg "$new is already present: $repo will be just removed"
        fi
        re="/$(basename "$root" | sed 's/\./\\./g')/$repo([,/[:space:]]|$)"
        for f in "$CONFDIR"/*.conf; do
            [[ ! -f $f ]] && continue
            [[ ! -r $f ]] && msg "${YELLOW}cannot read $f: check it by hand${CLR}" && continue
            grep -qE "^[^#;]*$re" "$f" || continue
            [[ ! -w $f ]] && skip "cannot write $f" && return
            confs+=("$f")
        done
        [[ ${#confs[@]} -gt 0 ]] && msg "configuration files to update: ${confs[*]}"
    fi

    # The new copy is made beside the old one, so the replacement is just a rename
    src="$dst"
    if [[ $have -eq 0 ]]; then
        STAGE="$root/.settle_$repo.$$"
        src="$STAGE"
        [[ $EXECUTE -eq 0 ]] && depth="--depth=1"
        msg "downloading $url $branch ..."
        if ! git clone -q $depth --single-branch -b "$branch" "$url" "$STAGE"; then
            rm -rf "$STAGE"
            skip "download failed"
            return
        fi
    fi
    if ! report=$(compare_modules "$root" "$repo" "$cur" "$src"); then
        rm -rf "$STAGE"
        skip "cannot compare the modules"
        return
    fi
    x=$(awk '$1=="found"{print $2" (now from "$3")"}' <<<"$report" | paste -sd,)
    [[ -n $x ]] && msg "modules provided by another repository: $x"
    x=$(awk '$1=="unread"{print $2}' <<<"$report" | paste -sd,)
    [[ -n $x ]] && msg "${YELLOW}unreadable manifests: $x${CLR}"
    lost=$(awk '$1=="lost"{print $2}' <<<"$report" | paste -sd,)
    [[ -n $lost ]] && msg "${RED}modules which will be NO LONGER AVAILABLE: $lost${CLR}"
    libs=""
    py="$root/venv_odoo/bin/python"
    for lib in $(awk '$1=="pylib"{print $2}' <<<"$report"); do
        [[ -x $py ]] && "$py" -c "import $lib" 2>/dev/null || libs="$libs $lib"
    done
    [[ -n $libs ]] && msg "${YELLOW}Python libraries to check in venv_odoo:$libs${CLR}"
    x=$(awk '$1=="update"{print $2}' <<<"$report" | paste -sd,)
    [[ -n $x ]] && msg "modules with another version, to update where installed: $x"

    if [[ $EXECUTE -eq 0 ]]; then
        rm -rf "$STAGE"
        msg "${GREEN}would be replaced${CLR} (dry run)"
        ctr_upd=$((ctr_upd + 1))
        return
    fi
    if [[ -n $lost || $YES -eq 0 ]] && ! confirm "Replace $cur by OCA $new"; then
        rm -rf "$STAGE"
        skip "not confirmed"
        return
    fi
    local bak="$BACKUP/$(basename "$root")"
    if [[ -e $bak/$repo ]] || ! mkdir -p "$bak"; then
        rm -rf "$STAGE"
        skip "cannot use backup directory $bak"
        return
    fi
    cbak="$bak/conf_$repo"
    if [[ ${#confs[@]} -gt 0 ]]; then
        if ! (umask 077 && mkdir -p "$cbak") || ! cp -p "${confs[@]}" "$cbak/"; then
            rm -rf "$STAGE"
            skip "cannot backup the configuration files in $cbak"
            return
        fi
    fi
    # Both renames are in the same directory: the repository is missing for an instant
    local old="$root/.settle_old_$repo.$$"
    if ! mv -T "$cur" "$old"; then
        rm -rf "$STAGE"
        skip "cannot move $cur"
        return
    fi
    if [[ $have -eq 0 ]] && ! mv -T "$STAGE" "$dst"; then
        mv -T "$old" "$cur"
        rm -rf "$STAGE"
        skip "replacement failed, old repository restored"
        return
    fi
    STAGE=""
    for f in "${confs[@]}"; do
        # Write into the same file, in order to keep owner and permissions
        x=$(conf_new_path "$f" "$(basename "$root")" "$repo" "$new" && echo .) &&
            printf "%s" "${x%.}" >"$f" && continue
        for x in "${confs[@]}"; do cat "$cbak/$(basename "$x")" >"$x"; done
        [[ $have -eq 0 ]] && rm -rf "$dst"
        mv -T "$old" "$cur"
        skip "cannot update $f, everything restored"
        return
    done
    if mv -T "$old" "$bak/$repo"; then
        old="$bak/$repo"
    else
        msg "${RED}backup not moved, the old repository is in $old${CLR}"
    fi
    msg "${GREEN}replaced${CLR}, now $(git_org "$dst") $new $(git -C "$dst" log -1 --format=%h)"
    x="mv -T '$old' '$cur'"
    [[ $have -eq 0 ]] && x="rm -rf '$dst' && $x"
    msg "to undo: $x"
    [[ ${#confs[@]} -gt 0 ]] && msg "and restore the configuration files from $cbak"
    ctr_upd=$((ctr_upd + 1))
    CHANGED="$CHANGED $root"
}

rename_repo() {
    # Rename a zeroincombenze repository: $1=root $2=old_name $3=new_name
    # Directory, git remotes and configuration files are settled together; every part
    # already right is left as is, so it can be run again after a partial change
    local root="$1" old="$2" new="$3"
    local cur="$root/$old" dst="$root/$new" bak
    local dir re url x f tmp move=0 confs=() remotes=() done_confs=()
    echo -e "  ${YELLOW}$old -> $new${CLR}"
    [[ -L $cur ]] && skip "$cur is a symbolic link, remove it if no more used" && return
    [[ -e $cur && -e $dst ]] && skip "both $old and $new are present" && return
    [[ -e $cur ]] && move=1 && dir="$cur" || dir="$dst"
    [[ ! -e $dir ]] && msg "not present, nothing to do" && return
    [[ ! -d $dir/.git ]] && skip "$dir is not a git repository" && return
    x=$(git_org "$dir")
    [[ $x != "zeroincombenze" ]] && skip "owned by '$x'" && return
    [[ ! -O $dir ]] && skip "$dir is not owned by user $(id -un)" && return

    re="zeroincombenze/$old(\.git)?$"
    for x in $(git -C "$dir" remote); do
        [[ $(git -C "$dir" config --get "remote.$x.url") =~ $re ]] && remotes+=("$x")
    done
    # Path of repository in configuration files, comments excluded
    re="/$(basename "$root" | sed 's/\./\\./g')/$old"
    for f in "$CONFDIR"/*.conf; do
        [[ ! -f $f ]] && continue
        [[ ! -r $f ]] && msg "${YELLOW}cannot read $f: check it by hand${CLR}" && continue
        grep -qE "^[^#;]*$re([,/[:space:]]|$)" "$f" || continue
        [[ ! -w $f ]] && skip "cannot write $f" && return
        confs+=("$f")
    done
    if [[ $move -eq 0 && ${#remotes[@]} -eq 0 && ${#confs[@]} -eq 0 ]]; then
        msg "${GREEN}already renamed${CLR}"
        return
    fi

    [[ $move -ne 0 ]] && msg "directory: $cur -> $dst"
    [[ ${#remotes[@]} -gt 0 ]] && msg "git remotes to update: ${remotes[*]}"
    [[ ${#confs[@]} -gt 0 ]] && msg "configuration files to update: ${confs[*]}"
    [[ $move -ne 0 && ${#confs[@]} -eq 0 ]] &&
        msg "${YELLOW}no configuration file in $CONFDIR contains $cur${CLR}"
    x=$(find "$root" -maxdepth 2 -type l -lname "*$old*" 2>/dev/null | paste -sd,)
    [[ -n $x ]] && msg "${YELLOW}symbolic links to fix by hand: $x${CLR}"
    if [[ $EXECUTE -eq 0 ]]; then
        msg "${GREEN}would be renamed${CLR} (dry run)"
        ctr_upd=$((ctr_upd + 1))
        return
    fi
    if [[ $YES -eq 0 ]] && ! confirm "Rename $old to $new in $root"; then
        skip "not confirmed"
        return
    fi

    bak="$BACKUP/$(basename "$root")/conf"
    if [[ ${#confs[@]} -gt 0 ]]; then
        if ! (umask 077 && mkdir -p "$bak") || ! cp -p "${confs[@]}" "$bak/"; then
            skip "cannot backup the configuration files in $bak"
            return
        fi
    fi
    if [[ $move -ne 0 ]] && ! mv -T "$cur" "$dst"; then
        skip "cannot rename $cur"
        return
    fi
    for f in "${confs[@]}"; do
        # Write into the same file, in order to keep owner and permissions
        done_confs+=("$f")
        tmp=$(sed -E "/^[^#;]*\//s#($(dirname "$re"))/$old([,/[:space:]]|\$)#\1/$new\2#g" \
            "$f" && echo .) && printf "%s" "${tmp%.}" >"$f" && continue
        for x in "${done_confs[@]}"; do cat "$bak/$(basename "$x")" >"$x"; done
        [[ $move -ne 0 ]] && mv -T "$dst" "$cur"
        skip "cannot update $f, everything restored"
        return
    done
    for x in "${remotes[@]}"; do
        url=$(git -C "$dst" config --get "remote.$x.url")
        git -C "$dst" remote set-url "$x" "$(sed -E "s#/$old(\.git)?\$#/$new\1#" <<<"$url")"
    done
    msg "${GREEN}renamed${CLR}"
    [[ ${#confs[@]} -gt 0 ]] && msg "old configuration files are in $bak"
    ctr_upd=$((ctr_upd + 1))
    CHANGED="$CHANGED $root"
}

add_rename_conf() {
    # Print the configuration file $1 with the couples $2 in [steady_migration]
    # Other couples already present are kept; if nothing is missing, no difference
    python3 -I - "$@" <<'EOP'
import io
import re
import sys

RE_COUPLE = re.compile(r"\(\s*['\"]?(\w+)['\"]?\s*,\s*['\"]?(\w+)['\"]?\s*\)")
with io.open(sys.argv[1], encoding="utf-8", newline="") as fd:
    lines = fd.read().splitlines(True)
eol = "\r\n" if lines and lines[0].endswith("\r\n") else "\n"
section = first = last = None
inside = False
for ix, ln in enumerate(lines):
    if ln.startswith("["):
        inside = ln.split("]")[0] == "[steady_migration"
        section = ix if inside else section
        in_option = False
    elif not inside or not ln.strip() or ln[0] in "#;":
        continue
    elif ln[0].isspace():
        last = ix if in_option else last  # continuation line
    else:
        in_option = re.match(r"module_rename\s*[=:]", ln, re.I) is not None
        if in_option:
            first = last = ix
present = RE_COUPLE.findall("".join(lines[first:last + 1])) if last is not None else []
missing = [x for x in RE_COUPLE.findall(sys.argv[2]) if x not in present]
if missing:
    value = ", ".join("(%s, %s)" % x for x in missing)
    if last is not None:
        text = lines[last].rstrip()
        tail = "]" if text.endswith("]") else ""
        text = text[: len(text) - len(tail)].rstrip()
        lines[last] = text + (", " if present else " ") + value + tail + eol
    else:
        value = "module_rename = %s%s" % (value, eol)
        if section is None:
            if lines and not lines[-1].endswith("\n"):
                lines[-1] += eol
            lines += [eol, "[steady_migration]" + eol, value]
        else:
            if not lines[section].endswith("\n"):
                lines[section] += eol
            lines.insert(section + 1, value)
with io.open(sys.stdout.fileno(), "w", encoding="utf-8", newline="") as fd:
    fd.write("".join(lines))
EOP
}

rename_modules() {
    # Rename the modules in the databases: $1=root
    local root="$1" name f re bak db dbs conf opts found=0 confs=()
    name=$(basename "$root")
    echo -e "  ${YELLOW}rename modules $MODULE_RENAME${CLR}"
    re="/${name//./\\.}([,/[:space:]]|$)"
    for f in "$CONFDIR"/*.conf; do
        [[ ! -f $f ]] && continue
        [[ ! -r $f ]] && msg "${YELLOW}cannot read $f: check it by hand${CLR}" && continue
        grep -qE "^addons_path.*$re" "$f" && confs+=("$f")
    done
    for f in "${confs[@]}"; do
        found=1
        TMPCONF=$(mktemp) # private: it may contain passwords
        if ! add_rename_conf "$f" "$MODULE_RENAME" >"$TMPCONF" || [[ ! -s $TMPCONF ]]; then
            skip "cannot parse $f"
            rm -f "$TMPCONF"
            continue
        fi
        conf="$f"
        opts=""
        if cmp -s "$f" "$TMPCONF"; then
            msg "$f: [steady_migration] already right"
        elif [[ $EXECUTE -eq 0 ]]; then
            msg "$f: [steady_migration] ${GREEN}would be updated${CLR} (dry run)"
        else
            bak="$BACKUP/$name/conf"
            # Do not overwrite the copy made by rename_repo: it is the original file
            if [[ ! -w $f ]] || ! (umask 077 && mkdir -p "$bak") ||
                { [[ ! -e $bak/$(basename "$f") ]] && ! cp -p "$f" "$bak/"; }; then
                skip "cannot write or backup $f"
                rm -f "$TMPCONF"
                continue
            fi
            # Write into the same file, in order to keep owner and permissions
            if ! cat "$TMPCONF" >"$f"; then
                cat "$bak/$(basename "$f")" >"$f"
                skip "cannot update $f, original restored"
                rm -f "$TMPCONF"
                continue
            fi
            msg "$f: [steady_migration] ${GREEN}updated${CLR}, old file is in $bak"
        fi
        [[ $EXECUTE -eq 0 ]] && conf="$TMPCONF" && opts="-n"
        dbs="$DBS"
        if [[ -n $DBS ]]; then
            # A database belongs to one configuration file only
            if [[ ${#confs[@]} -gt 1 ]] && ! confirm "Is $DBS of $(basename "$f")"; then
                msg "$(basename "$f") not used for $DBS"
                dbs=""
            fi
        elif { true </dev/tty; } 2>/dev/null; then
            echo -n "    Databases of $(basename "$f") (space separated, empty=none)? "
            read -r dbs </dev/tty
        else
            msg "${YELLOW}no terminal to ask for the databases, run by hand:${CLR}"
            msg "$RENAME_CMD -c $f -d DB"
        fi
        for db in ${dbs//,/ }; do
            if [[ ! $db =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]*$ ]]; then
                skip "invalid database name '$db'"
                continue
            fi
            msg "\$ $(basename "$RENAME_CMD") -c $f -d $db $opts"
            if "$RENAME_CMD" -c "$conf" -d "$db" $opts </dev/null 2>&1 | sed "s/^/    /"
                [[ ${PIPESTATUS[0]} -eq 0 ]]; then
                ctr_ren=$((ctr_ren + 1))
            else
                skip "modules of database $db not renamed"
            fi
        done
        rm -f "$TMPCONF"
    done
    TMPCONF=""
    [[ $found -eq 0 ]] && msg "no configuration file in $CONFDIR for $root"
}

# ---------------------------------------------------------------- main

CONFDIR="/etc/odoo"
EXECUTE=0
FORCE=0
RENAME=0
DBS=""
YES=0
BACKUP="$HOME/tmp/settle_oca_repos_$(date +%Y%m%d_%H%M%S)"
args=()
for x in "$@"; do
    [[ $x == "--rename-modules" ]] && x="-r"
    args+=("$x")
done
set -- "${args[@]}"
while getopts ":hVfrxyd:B:C:" opt; do
    case $opt in
    h) usage; exit 0 ;;
    V) echo "$VERSION"; exit 0 ;;
    f) FORCE=1 ;;
    r) RENAME=1 ;;
    x) EXECUTE=1 ;;
    y) YES=1 ;;
    d) DBS="${DBS:+$DBS,}$OPTARG" ;;
    B) BACKUP=$(readlink -m "$OPTARG") ;;
    C) CONFDIR=$(readlink -m "$OPTARG") ;;
    *) usage >&2; exit 1 ;;
    esac
done
shift $((OPTIND - 1))
for x in git python3; do
    ! command -v $x >/dev/null && echo "Command $x not found!" >&2 && exit 1
done
[[ $EUID -eq 0 ]] && echo "Do not run as root: run as the owner of Odoo files" >&2 && exit 1

ROOTS=("$@")
if [[ ${#ROOTS[@]} -eq 0 ]]; then
    echo "Missing ODOO_ROOT!" >&2
    usage >&2
    exit 1
fi
if [[ -n $DBS && ( $RENAME -eq 0 || ${#ROOTS[@]} -gt 1 ) ]]; then
    echo "Switch -d requires -r and just one ODOO_ROOT!" >&2
    exit 1
fi
if [[ $RENAME -ne 0 ]]; then
    RENAME_CMD=$(command -v rename_odoo_module)
    # Same bin directory, when virtual environment is not active
    [[ -z $RENAME_CMD ]] && RENAME_CMD="$(dirname "$(readlink -f "$0")")/rename_odoo_module"
    [[ ! -x $RENAME_CMD ]] && echo "Command rename_odoo_module not found!" >&2 && exit 1
fi

ctr_upd=0
ctr_skip=0
ctr_ren=0
CHANGED=""
STAGE=""
TMPCONF=""
trap '[[ -n $STAGE ]] && rm -rf "$STAGE"; [[ -n $TMPCONF ]] && rm -f "$TMPCONF"' EXIT
trap 'exit 130' INT TERM
[[ $EXECUTE -eq 0 ]] && echo -e "${YELLOW}DRY RUN: nothing will be changed${CLR}"
for root in "${ROOTS[@]}"; do
    root=$(readlink -f "$root")
    branch=$(branch_of_root "$root")
    echo -e "${GREEN}$root${CLR} ($branch)"
    [[ ! -d $root ]] && skip "directory not found" && continue
    [[ -z $branch ]] && skip "cannot get the Odoo version from the name" && continue
    run_actions "$root" "$branch"
    [[ $RENAME -ne 0 ]] && rename_modules "$root"
done

echo ""
if [[ $EXECUTE -eq 0 ]]; then
    echo "$ctr_upd repositories to change, $ctr_skip skipped"
    [[ $ctr_upd -gt 0 ]] && echo "Run again with -x to execute"
else
    echo "$ctr_upd repositories changed, $ctr_skip skipped"
fi
[[ $RENAME -ne 0 ]] && echo "$ctr_ren databases processed by rename_odoo_module"
if [[ -n $CHANGED ]]; then
    [[ -d $BACKUP ]] && echo "Old copies are in $BACKUP"
    echo "Restart Odoo of:$(tr ' ' '\n' <<<"$CHANGED" | sort -u | tr '\n' ' ')"
    echo "then update the installed modules listed above, if any."
fi
[[ $ctr_skip -gt 0 ]] && exit 2
exit 0
