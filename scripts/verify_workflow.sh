#!/usr/bin/env bash
# 可重复验证脚本：从干净源码直接跑通「样例生成 → 校验 → 确认 → 脱敏扫描 → 规则自检 → 全量测试」。
# 所有输出同时写入 round 根 logs/task45-verify.log；项目子目录不残留 __pycache__/.pytest_cache。
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ROUND_DIR="$(cd "${PROJECT_DIR}/.." && pwd)"
LOG_DIR="${ROUND_DIR}/logs"
LOG_FILE="${LOG_DIR}/task45-verify.log"

mkdir -p "${LOG_DIR}"
: > "${LOG_FILE}"

log() {
    printf '%s\n' "$*" | tee -a "${LOG_FILE}"
}

run() {
    log ""
    log ">>> $*"
    "$@" 2>&1 | tee -a "${LOG_FILE}"
    local rc=${PIPESTATUS[0]}
    if [ "${rc}" -ne 0 ]; then
        log "<<< 失败：退出码 ${rc}"
        return "${rc}"
    fi
    log "<<< 成功：退出码 0"
    return 0
}

cd "${PROJECT_DIR}" || exit 1
# 使用相对路径覆盖 PYTHONPATH：既有环境里的 C:\... 路径用 : 拼接会让 Windows Python 解析失败。
export PYTHONPATH="src"
export PYTHONDONTWRITEBYTECODE=1
export QT_QPA_PLATFORM=offscreen

log "===== 可重复验证开始 ====="
log "时间：$(date '+%Y-%m-%dT%H:%M:%S')"
log "项目目录：${PROJECT_DIR}"

rc=0

run python -m mi_settlement_check.cli --version || rc=1
run python scripts/generate_sample_batch.py --out data/samples/settlement_2026-10.csv || rc=1
run python -m mi_settlement_check.cli rules --check --ruleset rulesets/settlement_v1.yaml || rc=1
run python -m mi_settlement_check.cli validate data/samples/settlement_2026-10.csv --ruleset rulesets/settlement_v1.yaml --out out || rc=1

BATCH_REF="2026-10-ALL-bab0cab4"
if [ -d "out/${BATCH_REF}" ]; then
    run python -m mi_settlement_check.cli confirm --out out --batch-ref "${BATCH_REF}" --accept-all || rc=1
else
    log ">>> 批次目录 out/${BATCH_REF} 不存在，从 validate 回显推断批次号"
    BATCH_REF="$(grep -o '"batch_ref": "[^"]*"' "${LOG_FILE}" | tail -1 | cut -d'"' -f4)"
    if [ -n "${BATCH_REF}" ] && [ -d "out/${BATCH_REF}" ]; then
        run python -m mi_settlement_check.cli confirm --out out --batch-ref "${BATCH_REF}" --accept-all || rc=1
    else
        log "<<< 失败：无法确定批次目录"
        rc=1
    fi
fi

run python -m mi_settlement_check.cli audit --scan out || rc=1
run python -m mi_settlement_check.cli doctor || rc=1
run python -m pytest -q -p no:cacheprovider || rc=1

log ""
log "===== 产物存在性检查 ====="
for f in diff.md summary.json queue.json batch.json baseline_compare.json scale_metrics.json headers.json rows.json fixed.csv; do
    target="out/${BATCH_REF}/${f}"
    if [ -f "${target}" ]; then
        log "存在：${target}"
    else
        log "缺失：${target}"
        rc=1
    fi
done

if [ -f rulesets/coverage_report.json ]; then
    log "存在：rulesets/coverage_report.json"
else
    log "缺失：rulesets/coverage_report.json"
    rc=1
fi

log ""
if [ "${rc}" -eq 0 ]; then
    log "===== 可重复验证通过 ====="
else
    log "===== 可重复验证失败：请检查上面的失败步骤 ====="
fi
exit "${rc}"
