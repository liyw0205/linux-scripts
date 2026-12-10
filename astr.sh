#!/usr/bin/env bash
# AstrBot 管理脚本（单文件备份版）
# 备份: 复制本文件即可
# 部署: bash /root/astr.sh deploy
# 或:   /root/astr.sh deploy

set -euo pipefail

APP_DIR="${ASTR_APP_DIR:-/root/AstrBot}"
VENV_DIR="${ASTR_VENV_DIR:-/root/myenv}"
APP_PID_FILE="${ASTR_APP_PID_FILE:-${APP_DIR}/astr.pid}"
SUPERVISOR_PID_FILE="${ASTR_SUPERVISOR_PID_FILE:-${APP_DIR}/astr-supervisor.pid}"
STOP_FILE="${ASTR_STOP_FILE:-${APP_DIR}/astr.stop}"
LOG_FILE="${ASTR_LOG_FILE:-${APP_DIR}/astr.log}"
LOG_MAX_SIZE_MB="${ASTR_LOG_MAX_SIZE_MB:-50}"
PYTHON="${ASTR_PYTHON:-${VENV_DIR}/bin/python}"
RESTART_DELAY="${ASTR_RESTART_DELAY:-3}"
SELF="${ASTR_SELF:-${BASH_SOURCE[0]}}"
SCREEN_SESSION="${ASTR_SCREEN_SESSION:-AstrBot}"

usage() {
    cat <<EOF
用法:
  astr start                  使用 screen 守护启动 AstrBot
  astr stop                   停止 AstrBot
  astr restart                重启 AstrBot
  astr status                 查看状态
  astr log                    查看并跟随日志
  astr install                安装依赖、克隆仓库并创建虚拟环境
  astr update                 拉取 upstream 后重置代码并在虚拟环境中刷新依赖
  astr patch                  更新 AstrBot 代码并刷新 Python 依赖
  astr deploy                 将本脚本安装到系统命令 (默认 /usr/local/bin/astr)

screen 会话名: ${SCREEN_SESSION}
目录: ${APP_DIR}
虚拟环境: ${VENV_DIR}
EOF
}

read_pid_file() {
    local file="$1"
    local pid

    [[ -f "${file}" ]] || return 1
    IFS= read -r pid < "${file}" || true
    [[ "${pid}" =~ ^[0-9]+$ ]] || return 1
    printf '%s\n' "${pid}"
}

read_app_pid() {
    read_pid_file "${APP_PID_FILE}"
}

read_supervisor_pid() {
    read_pid_file "${SUPERVISOR_PID_FILE}"
}

is_running() {
    local pid="${1:-}"
    [[ -n "${pid}" ]] && kill -0 "${pid}" 2>/dev/null
}


rotate_log_if_needed() {
    local log_file="${1:-${LOG_FILE}}"
    local max_mb="${2:-${LOG_MAX_SIZE_MB}}"
    local max_bytes size human_size

    [[ "${max_mb}" =~ ^[0-9]+$ ]] || max_mb=50
    max_bytes=$((max_mb * 1024 * 1024))

    [[ -f "${log_file}" ]] || return 0

    size="$(stat -c%s "${log_file}" 2>/dev/null || echo 0)"
    [[ "${size}" =~ ^[0-9]+$ ]] || size=0
    (( size < max_bytes )) && return 0

    if command -v numfmt >/dev/null 2>&1; then
        human_size="$(numfmt --to=iec-i --suffix=B "${size}" 2>/dev/null || echo "${size}B")"
    else
        human_size="${size} bytes"
    fi

    : > "${log_file}"
    printf '[%s] Log rotated: previous size %s exceeded %sMB limit; log truncated.\n'         "$(date '+%Y-%m-%d %H:%M:%S')" "${human_size}" "${max_mb}" >> "${log_file}"
}

log_event() {
    rotate_log_if_needed
    mkdir -p "$(dirname "${LOG_FILE}")"
    printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >> "${LOG_FILE}"
}


install_requirements() {
    local venv_dir="$1"
    local requirements_file="$2"
    local python_bin="${venv_dir}/bin/python"
    local activate_file="${venv_dir}/bin/activate"

    [[ -x "${python_bin}" ]] || return 1
    [[ -f "${activate_file}" ]] || return 1
    [[ -f "${requirements_file}" ]] || return 1
    (
        # shellcheck disable=SC1090
        source "${activate_file}"
        "${python_bin}" -m pip install -U pip
        "${python_bin}" -m pip install -r "${requirements_file}"
    )
}

venv_activation_target() {
    local venv_dir="$1"
    local activate_file="${venv_dir}/bin/activate"

    [[ -f "${activate_file}" ]] || return 1
    (
        set +u
        VIRTUAL_ENV=
        # shellcheck disable=SC1090
        source "${activate_file}" >/dev/null 2>&1
        printf '%s\n' "${VIRTUAL_ENV:-}"
    )
}

venv_is_usable() {
    local venv_dir="$1"
    local target
    local version

    [[ -x "${venv_dir}/bin/python" && -x "${venv_dir}/bin/pip" && -f "${venv_dir}/bin/activate" ]] || return 1
    target="$(venv_activation_target "${venv_dir}")" || return 1
    [[ "${target}" == "${venv_dir}" ]] || return 1
    if [[ -n "${ASTR_VENV_VERSION:-}" ]]; then
        version="${ASTR_VENV_VERSION}"
    else
        version="$("${venv_dir}/bin/python" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null || true)"
    fi
    [[ "${version}" == "3.13" ]]
}

build_venv_at_path() {
    local venv_dir="$1"
    local requirements_file="$2"

    if [[ -e "${venv_dir}" && ! -d "${venv_dir}" ]]; then
        echo "虚拟环境路径已存在且不是目录: ${venv_dir}" >&2
        return 1
    fi
    if [[ -d "${venv_dir}" && -n "$(ls -A "${venv_dir}" 2>/dev/null || true)" ]]; then
        echo "虚拟环境目录已存在但不可用，拒绝覆盖: ${venv_dir}" >&2
        return 1
    fi

    rmdir "${venv_dir}" 2>/dev/null || true
    # ASTR_VENV_PYTHON lets tests and preinstalled deployments pick a verified
    # 3.13 interpreter. The default remains the standard python3 command.
    local venv_python="${ASTR_VENV_PYTHON:-python3}"
    if ! "${venv_python}" -m venv "${venv_dir}" || ! install_requirements "${venv_dir}" "${requirements_file}"; then
        rm -rf "${venv_dir}"
        return 1
    fi
}

# GitHub 加速镜像（空行表示直连回退；顺序为优先尝试）
get_github_mirrors() {
    echo "https://ghfast.top/"
    echo "https://gh-proxy.net/"
    echo "https://gh.llkk.cc/"
    echo "https://ghproxy.net/"
    echo "https://ghfile.geekertao.top/"
    echo "https://git.yylx.win/"
    echo "https://github.dpik.top/"
    echo "https://hub.gitmirror.com/"
    echo "https://gitproxy.click/"
    echo "https://gh-proxy.com/"
    echo ""
}

mirror_clone_url() {
    local mirror="$1"
    local repo_url="$2"

    if [[ -z "${mirror}" ]]; then
        printf '%s\n' "${repo_url}"
        return 0
    fi
    printf '%s%s\n' "${mirror}" "${repo_url}"
}

git_clone_depth1() {
    local clone_url="$1"
    local dest="$2"
    local timeout_sec="${ASTR_CLONE_TIMEOUT:-120}"

    if command -v timeout >/dev/null 2>&1; then
        GIT_HTTP_VERSION=HTTP/1.1 timeout "${timeout_sec}" \
            git -c http.version=HTTP/1.1 clone --depth 1 "${clone_url}" "${dest}"
    else
        GIT_HTTP_VERSION=HTTP/1.1 git -c http.version=HTTP/1.1 clone --depth 1 "${clone_url}" "${dest}"
    fi
}

is_github_https_url() {
    local repo_url="$1"
    [[ "${repo_url}" =~ ^https://(www\.)?github\.com/ ]]
}

clone_looks_valid() {
    local dest="$1"

    [[ -d "${dest}/.git" ]] || return 1
    git -C "${dest}" rev-parse --verify HEAD >/dev/null 2>&1 || return 1
    # 空仓库也能 clone 成功，必须拒绝
    [[ -n "$(git -C "${dest}" rev-list -n 1 HEAD 2>/dev/null || true)" ]] || return 1
    return 0
}

clone_repo_with_mirrors() {
    local repo_url="$1"
    local dest="$2"
    local mirror clone_url use_mirrors=0

    rmdir "${dest}" 2>/dev/null || true
    if [[ -e "${dest}" ]]; then
        echo "克隆目标已存在: ${dest}" >&2
        return 1
    fi

    if is_github_https_url "${repo_url}"; then
        use_mirrors=1
    fi

    if [[ "${use_mirrors}" -eq 0 ]]; then
        echo "克隆仓库: ${repo_url}"
        rm -rf "${dest}"
        if git_clone_depth1 "${repo_url}" "${dest}" && clone_looks_valid "${dest}"; then
            return 0
        fi
        rm -rf "${dest}"
        echo "克隆失败: ${repo_url}" >&2
        return 1
    fi

    while IFS= read -r mirror; do
        clone_url="$(mirror_clone_url "${mirror}" "${repo_url}")"
        if [[ -z "${mirror}" ]]; then
            echo "尝试直连克隆: ${repo_url}"
        else
            echo "尝试加速克隆: ${mirror}"
        fi
        rm -rf "${dest}"
        if git_clone_depth1 "${clone_url}" "${dest}" && clone_looks_valid "${dest}"; then
            if git -C "${dest}" remote get-url origin >/dev/null 2>&1; then
                git -C "${dest}" remote set-url origin "${repo_url}" || true
            fi
            return 0
        fi
        rm -rf "${dest}"
    done < <(get_github_mirrors)

    echo "所有加速源与直连克隆均失败: ${repo_url}" >&2
    return 1
}

install_astr() {
    local repo_url="${ASTR_REPO_URL:-https://github.com/AstrBotDevs/AstrBot.git}"
    local base_dir app_name venv_parent venv_name tmp_app backup_venv=""
    local reuse_existing_venv=0

    echo "开始安装 AstrBot..."

    if command -v apt-get >/dev/null 2>&1; then
        apt-get update -qq
        apt-get install -y git python3 python3-pip python3-venv screen
    elif command -v dnf >/dev/null 2>&1; then
        dnf install -y git python3 python3-pip screen
    else
        echo "请手动安装 git、python3、python3-venv、screen 后重试" >&2
        return 1
    fi

    venv_parent="$(dirname "${VENV_DIR}")"
    venv_name="$(basename "${VENV_DIR}")"

    if [[ -d "${APP_DIR}/.git" ]]; then
        if venv_is_usable "${VENV_DIR}"; then
            echo "检测到已有 AstrBot 安装: ${APP_DIR}"
            echo "如需更新代码或依赖，请执行: astr update"
            return 0
        fi
        if [[ ! -f "${APP_DIR}/requirements.txt" ]]; then
            echo "未找到 ${APP_DIR}/requirements.txt" >&2
            return 1
        fi
        mkdir -p "${venv_parent}"
        if [[ -d "${VENV_DIR}" && -n "$(ls -A "${VENV_DIR}" 2>/dev/null || true)" ]]; then
            backup_venv="$(mktemp -d "${venv_parent}/.${venv_name}.backup.XXXXXX")" || return 1
            rmdir "${backup_venv}"
            if ! mv "${VENV_DIR}" "${backup_venv}"; then
                rm -rf "${backup_venv}"
                return 1
            fi
        fi
        if ! build_venv_at_path "${VENV_DIR}" "${APP_DIR}/requirements.txt"; then
            if [[ -n "${backup_venv}" ]]; then
                rm -rf "${VENV_DIR}"
                mv "${backup_venv}" "${VENV_DIR}" 2>/dev/null || true
            fi
            return 1
        fi
        [[ -n "${backup_venv}" ]] && rm -rf "${backup_venv}"
        echo "AstrBot 安装完成"
        echo "启动: astr start"
        return 0
    fi

    if [[ -e "${APP_DIR}" && ! -d "${APP_DIR}" ]]; then
        echo "应用路径已存在且不是目录: ${APP_DIR}" >&2
        return 1
    fi
    if [[ -d "${APP_DIR}" && -n "$(ls -A "${APP_DIR}" 2>/dev/null || true)" ]]; then
        echo "应用目录已存在但不是完整安装，拒绝覆盖: ${APP_DIR}" >&2
        return 1
    fi
    if [[ -e "${VENV_DIR}" && ! -d "${VENV_DIR}" ]]; then
        echo "虚拟环境路径已存在且不是目录: ${VENV_DIR}" >&2
        return 1
    fi
    if [[ -d "${VENV_DIR}" && -n "$(ls -A "${VENV_DIR}" 2>/dev/null || true)" ]]; then
        if ! venv_is_usable "${VENV_DIR}"; then
            echo "虚拟环境目录已存在但不可用，拒绝覆盖: ${VENV_DIR}" >&2
            return 1
        fi
        reuse_existing_venv=1
        echo "复用已有虚拟环境，不删除或覆盖: ${VENV_DIR}"
    fi

    base_dir="$(dirname "${APP_DIR}")"
    app_name="$(basename "${APP_DIR}")"
    mkdir -p "${base_dir}" "${venv_parent}"
    tmp_app="$(mktemp -d "${base_dir}/.${app_name}.clone.XXXXXX")" || return 1

    if ! clone_repo_with_mirrors "${repo_url}" "${tmp_app}"; then
        rm -rf "${tmp_app}"
        return 1
    fi
    if [[ ! -f "${tmp_app}/requirements.txt" ]]; then
        echo "未找到 ${tmp_app}/requirements.txt" >&2
        rm -rf "${tmp_app}"
        return 1
    fi
    if [[ "${reuse_existing_venv}" -eq 1 ]] || venv_is_usable "${VENV_DIR}"; then
        if ! install_requirements "${VENV_DIR}" "${tmp_app}/requirements.txt"; then
            rm -rf "${tmp_app}"
            return 1
        fi
    elif ! build_venv_at_path "${VENV_DIR}" "${tmp_app}/requirements.txt"; then
        rm -rf "${tmp_app}"
        return 1
    fi

    rmdir "${APP_DIR}" 2>/dev/null || true
    if ! mv "${tmp_app}" "${APP_DIR}"; then
        rm -rf "${tmp_app}"
        if [[ "${reuse_existing_venv}" -eq 0 ]]; then
            rm -rf "${VENV_DIR}"
        fi
        return 1
    fi

    echo "AstrBot 安装完成"
    echo "启动: astr start"
}

patch_astr() {
    local old_head upstream new_head tmp_requirements venv_parent venv_name backup_venv=""

    if [[ ! -d "${APP_DIR}/.git" ]]; then
        echo "未找到 Git 仓库: ${APP_DIR}，请先执行 astr install" >&2
        return 1
    fi
    if ! venv_is_usable "${VENV_DIR}"; then
        echo "未找到 Python 3.13 虚拟环境: ${VENV_DIR}，请先执行 astr install" >&2
        return 1
    fi

    echo "更新 AstrBot 代码与依赖..."
    if ! git -C "${APP_DIR}" diff --quiet || ! git -C "${APP_DIR}" diff --cached --quiet; then
        echo "工作区存在未提交修改，拒绝自动更新: ${APP_DIR}" >&2
        return 1
    fi

    if ! old_head="$(git -C "${APP_DIR}" rev-parse HEAD)"; then
        return 1
    fi
    if ! git -C "${APP_DIR}" fetch --prune; then
        return 1
    fi
    if ! upstream="$(git -C "${APP_DIR}" rev-parse --abbrev-ref --symbolic-full-name '@{u}')"; then
        echo "当前分支未设置 upstream，无法安全 patch" >&2
        return 1
    fi
    if ! new_head="$(git -C "${APP_DIR}" rev-parse "${upstream}")"; then
        return 1
    fi
    if ! git -C "${APP_DIR}" merge-base --is-ancestor "${old_head}" "${new_head}"; then
        echo "远端更新不是当前 HEAD 的 fast-forward，拒绝 patch" >&2
        return 1
    fi

    venv_parent="$(dirname "${VENV_DIR}")"
    venv_name="$(basename "${VENV_DIR}")"
    mkdir -p "${venv_parent}"
    tmp_requirements="$(mktemp "${venv_parent}/.${venv_name}.requirements.XXXXXX")" || return 1

    if ! git -C "${APP_DIR}" show "${new_head}:requirements.txt" > "${tmp_requirements}"; then
        rm -f "${tmp_requirements}"
        return 1
    fi

    backup_venv="$(mktemp -d "${venv_parent}/.${venv_name}.backup.XXXXXX")" || {
        rm -f "${tmp_requirements}"
        return 1
    }
    rmdir "${backup_venv}"
    if ! mv "${VENV_DIR}" "${backup_venv}"; then
        rm -rf "${backup_venv}"
        rm -f "${tmp_requirements}"
        return 1
    fi
    if ! build_venv_at_path "${VENV_DIR}" "${tmp_requirements}"; then
        rm -rf "${VENV_DIR}"
        mv "${backup_venv}" "${VENV_DIR}" 2>/dev/null || true
        rm -f "${tmp_requirements}"
        return 1
    fi
    rm -f "${tmp_requirements}"

    if ! git -C "${APP_DIR}" merge --ff-only "${new_head}"; then
        rm -rf "${VENV_DIR}"
        mv "${backup_venv}" "${VENV_DIR}" 2>/dev/null || true
        git -C "${APP_DIR}" reset --hard "${old_head}" >/dev/null 2>&1 || true
        return 1
    fi

    rm -rf "${backup_venv}"
    echo "AstrBot patch 完成"
}

first_untracked_reset_conflict() {
    local repo_dir="$1"
    local target="$2"
    local path prefix type

    while IFS= read -r -d '' path; do
        [[ -n "${path}" ]] || continue
        if git -C "${repo_dir}" cat-file -e "${target}:${path}" 2>/dev/null; then
            printf '%s\n' "${path}"
            return 0
        fi

        prefix="${path}"
        while [[ "${prefix}" == */* ]]; do
            prefix="${prefix%/*}"
            type="$(git -C "${repo_dir}" cat-file -t "${target}:${prefix}" 2>/dev/null || true)"
            if [[ -n "${type}" && "${type}" != "tree" ]]; then
                printf '%s\n' "${path}"
                return 0
            fi
        done
    done < <(
        git -C "${repo_dir}" ls-files --others --exclude-standard -z
        git -C "${repo_dir}" ls-files --others --ignored --exclude-standard -z
    )

    return 1
}

update_astr() {
    local old_head upstream new_head untracked_conflict supervisor_pid app_pid

    if [[ ! -d "${APP_DIR}/.git" ]]; then
        echo "未找到 Git 仓库: ${APP_DIR}，请先执行 astr install" >&2
        return 1
    fi
    if ! venv_is_usable "${VENV_DIR}"; then
        echo "未找到 Python 3.13 虚拟环境: ${VENV_DIR}，请先执行 astr install" >&2
        return 1
    fi

    echo "更新 AstrBot 代码..."
    old_head="$(git -C "${APP_DIR}" rev-parse HEAD)" || return 1
    if ! git -C "${APP_DIR}" fetch --prune; then
        return 1
    fi
    if ! upstream="$(git -C "${APP_DIR}" rev-parse --abbrev-ref --symbolic-full-name '@{u}')"; then
        echo "当前分支未设置 upstream，无法安全 update" >&2
        return 1
    fi
    new_head="$(git -C "${APP_DIR}" rev-parse "${upstream}")" || return 1

    if untracked_conflict="$(first_untracked_reset_conflict "${APP_DIR}" "${new_head}")"; then
        echo "未跟踪本地文件会被远端覆盖，拒绝 update: ${APP_DIR}/${untracked_conflict}" >&2
        echo "请先移动或备份该文件后重试" >&2
        return 1
    fi

    echo "本地已跟踪修改将被远端覆盖；未跟踪文件会保留"
    if ! git -C "${APP_DIR}" reset --hard "${new_head}"; then
        return 1
    fi

    echo "进入虚拟环境并安装依赖: ${VENV_DIR}"
    if ! install_requirements "${VENV_DIR}" "${APP_DIR}/requirements.txt"; then
        if [[ "${new_head}" != "${old_head}" ]]; then
            git -C "${APP_DIR}" reset --hard "${old_head}" >/dev/null 2>&1 || true
        fi
        return 1
    fi

    supervisor_pid="$(read_supervisor_pid || true)"
    app_pid="$(read_app_pid || true)"
    if is_running "${supervisor_pid}" || is_running "${app_pid}"; then
        echo "AstrBot 已更新；当前进程仍在运行，建议执行 astr restart 使更新生效"
    fi
    echo "AstrBot update 完成"
}

deploy_astr() {
    local install_path="${ASTR_INSTALL_PATH:-/usr/local/bin/astr}"
    local source_path="${SELF}"

    if [[ ! -f "${source_path}" ]]; then
        echo "无法定位脚本自身: ${source_path}" >&2
        return 1
    fi

    install -m 755 "${source_path}" "${install_path}"
    echo "已部署到: ${install_path}"
    echo "可直接使用: astr <command>"
}


check_paths() {
    if [[ ! -d "${APP_DIR}" ]]; then
        echo "AstrBot directory not found: ${APP_DIR}" >&2
        exit 1
    fi
    if [[ ! -x "${PYTHON}" ]]; then
        echo "Python not found in virtualenv: ${PYTHON}" >&2
        exit 1
    fi
}

wait_for_exit() {
    local pid="${1:-}"
    local i
    for i in {1..20}; do
        if ! is_running "${pid}"; then
            return 0
        fi
        sleep 0.5
    done
    return 1
}

current_pgid() {
    local pid="${1:-}"
    [[ "${pid}" =~ ^[0-9]+$ ]] || return 1
    ps -o pgid= -p "${pid}" 2>/dev/null | tr -d '[:space:]' || true
}

require_screen() {
    if ! command -v screen >/dev/null 2>&1; then
        echo "screen not found, please install screen first" >&2
        exit 1
    fi
}

screen_session_exists() {
    local session="${1:-${SCREEN_SESSION}}"
    local listing

    command -v screen >/dev/null 2>&1 || return 1
    listing="$(screen -ls 2>/dev/null || true)"

    printf '%s\n' "${listing}" | awk -v name="${session}" '
        {
            session_name = $1
            sub(/^[0-9]+\./, "", session_name)
            if (session_name == name) found = 1
        }
        END { exit found ? 0 : 1 }
    '
}

stop_screen_session() {
    local session="${1:-${SCREEN_SESSION}}"

    screen_session_exists "${session}" || return 0
    screen -S "${session}" -X quit >/dev/null 2>&1 || true
}

start_screen_supervisor() {
    require_screen

    screen -dmS "${SCREEN_SESSION}" bash -c '
while true; do
    "$0" rotate-log
    "$0" supervise >> "$2" 2>&1
    code=$?
    if [[ -f "$1" ]]; then
        exit 0
    fi
    printf "[%s] AstrBot supervise exited with code %s, restarting in 3s\n" "$(date "+%Y-%m-%d %H:%M:%S")" "$code" >> "$2"
    sleep 3
done
' "${SELF}" "${STOP_FILE}" "${LOG_FILE}"
}

terminate_process() {
    local pid="${1:-}"
    local pgid
    if ! is_running "${pid}"; then
        return 0
    fi

    pgid="$(current_pgid "${pid}" || true)"
    if [[ -n "${pgid}" && "${pgid}" == "${pid}" ]]; then
        kill -- "-${pgid}" 2>/dev/null || kill "${pid}" 2>/dev/null || true
    else
        kill "${pid}" 2>/dev/null || true
    fi
    if wait_for_exit "${pid}"; then
        return 0
    fi

    if [[ -n "${pgid}" && "${pgid}" == "${pid}" ]]; then
        kill -9 -- "-${pgid}" 2>/dev/null || kill -9 "${pid}" 2>/dev/null || true
    else
        kill -9 "${pid}" 2>/dev/null || true
    fi
    wait_for_exit "${pid}" || true
}

stop_app() {
    local pid
    pid="$(read_app_pid || true)"
    if is_running "${pid}"; then
        terminate_process "${pid}"
    fi
    rm -f "${APP_PID_FILE}"
}

supervise() {
    check_paths
    mkdir -p "$(dirname "${LOG_FILE}")"
    echo "$$" > "${SUPERVISOR_PID_FILE}"

    shutdown_supervisor() {
        touch "${STOP_FILE}"
        stop_app || true
        rm -f "${SUPERVISOR_PID_FILE}"
        log_event "AstrBot supervisor stopped"
        exit 0
    }
    trap shutdown_supervisor TERM INT

    log_event "AstrBot supervisor started, pid=$$"
    while true; do
        if [[ -f "${STOP_FILE}" ]]; then
            shutdown_supervisor
        fi

        rotate_log_if_needed

        local existing_pid
        existing_pid="$(read_app_pid || true)"
        if is_running "${existing_pid}"; then
            log_event "Supervising existing AstrBot process, pid=${existing_pid}"
            while is_running "${existing_pid}"; do
                if [[ -f "${STOP_FILE}" ]]; then
                    shutdown_supervisor
                fi
                sleep 2
            done
            rm -f "${APP_PID_FILE}"
            log_event "AstrBot process exited unexpectedly, restarting in ${RESTART_DELAY}s"
            sleep "${RESTART_DELAY}"
            continue
        fi

        log_event "Starting AstrBot process"
        rotate_log_if_needed
        local exit_code
        if (
            cd "${APP_DIR}"
            source "${VENV_DIR}/bin/activate"
            setsid "${PYTHON}" -u main.py </dev/null >> "${LOG_FILE}" 2>&1 &
            echo "$!" > "${APP_PID_FILE}"
            wait "$!"
        ); then
            exit_code=0
        else
            exit_code=$?
        fi

        rm -f "${APP_PID_FILE}"
        if [[ -f "${STOP_FILE}" ]]; then
            shutdown_supervisor
        fi
        log_event "AstrBot process exited with code ${exit_code}, restarting in ${RESTART_DELAY}s"
        sleep "${RESTART_DELAY}"
    done
}

start() {
    check_paths

    local supervisor_pid
    supervisor_pid="$(read_supervisor_pid || true)"
    if is_running "${supervisor_pid}"; then
        local app_pid
        app_pid="$(read_app_pid || true)"
        if is_running "${app_pid}"; then
            echo "AstrBot daemon is already running, supervisor_pid=${supervisor_pid}, app_pid=${app_pid}"
        else
            echo "AstrBot daemon is already running, supervisor_pid=${supervisor_pid}"
        fi
        if screen_session_exists; then
            echo "screen session: ${SCREEN_SESSION}"
        else
            echo "screen session: not used yet; restart will move it into screen"
        fi
        exit 0
    fi

    if screen_session_exists; then
        echo "Found stale screen session: ${SCREEN_SESSION}, recreating it"
        stop_screen_session
        sleep 0.5
    fi

    rm -f "${SUPERVISOR_PID_FILE}" "${STOP_FILE}"
    mkdir -p "$(dirname "${LOG_FILE}")"
    rotate_log_if_needed
    start_screen_supervisor

    sleep 1
    supervisor_pid="$(read_supervisor_pid || true)"
    if is_running "${supervisor_pid}"; then
        local app_pid
        app_pid="$(read_app_pid || true)"
        if is_running "${app_pid}"; then
            echo "AstrBot daemon started in screen, supervisor_pid=${supervisor_pid}, app_pid=${app_pid}"
        else
            echo "AstrBot daemon started in screen, supervisor_pid=${supervisor_pid}"
        fi
        echo "screen session: ${SCREEN_SESSION}"
        echo "Log: ${LOG_FILE}"
    else
        echo "AstrBot daemon failed to start. Last log lines:" >&2
        tail -n 40 "${LOG_FILE}" >&2 || true
        exit 1
    fi
}

stop() {
    touch "${STOP_FILE}"

    local supervisor_pid
    supervisor_pid="$(read_supervisor_pid || true)"
    if is_running "${supervisor_pid}"; then
        kill "${supervisor_pid}" 2>/dev/null || true
        if ! wait_for_exit "${supervisor_pid}"; then
            kill -9 "${supervisor_pid}" 2>/dev/null || true
            wait_for_exit "${supervisor_pid}" || true
        fi
    fi

    local app_pid
    app_pid="$(read_app_pid || true)"
    if is_running "${app_pid}"; then
        stop_app
    fi

    rm -f "${SUPERVISOR_PID_FILE}" "${APP_PID_FILE}"
    stop_screen_session
    echo "AstrBot stopped"
}

restart() {
    echo "Restarting AstrBot..."
    stop
    rm -f "${STOP_FILE}"
    start
}

status() {
    local supervisor_pid app_pid
    supervisor_pid="$(read_supervisor_pid || true)"
    app_pid="$(read_app_pid || true)"

    if is_running "${supervisor_pid}" && is_running "${app_pid}"; then
        echo "AstrBot daemon is running, supervisor_pid=${supervisor_pid}, app_pid=${app_pid}"
    elif is_running "${supervisor_pid}"; then
        echo "AstrBot daemon is running, supervisor_pid=${supervisor_pid}"
        echo "AstrBot process is not running right now; supervisor may be restarting it"
    elif is_running "${app_pid}"; then
        echo "AstrBot is running without daemon, app_pid=${app_pid}"
    else
        echo "AstrBot is not running"
        [[ -f "${STOP_FILE}" ]] && echo "Manual stop flag: ${STOP_FILE}"
        [[ -f "${SUPERVISOR_PID_FILE}" ]] && echo "Stale supervisor pid file: ${SUPERVISOR_PID_FILE}"
        [[ -f "${APP_PID_FILE}" ]] && echo "Stale app pid file: ${APP_PID_FILE}"
    fi
    if screen_session_exists; then
        echo "screen session: ${SCREEN_SESSION}"
    fi
    exit 0
}

show_log() {
    rotate_log_if_needed
    touch "${LOG_FILE}"
    tail -n 200 -f "${LOG_FILE}"
}

main() {
    if [[ $# -eq 0 ]]; then
        usage
        exit 0
    fi

    case "${1:-}" in
        supervise)
            supervise
            ;;
        start)
            start
            ;;
        stop)
            stop
            ;;
        restart)
            restart
            ;;
        status)
            status
            ;;
        log)
            show_log
            ;;
        rotate-log)
            rotate_log_if_needed
            ;;
        install)
            install_astr
            ;;
        update)
            update_astr
            ;;
        patch)
            patch_astr
            ;;
        deploy|self-install)
            deploy_astr
            ;;
        -h|--help|help)
            usage
            exit 0
            ;;
        *)
            usage
            exit 1
            ;;
    esac
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    main "$@"
fi
