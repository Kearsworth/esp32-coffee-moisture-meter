#!/usr/bin/env bash
# Competition workspace (15–21 Nov 2026) in tmux. Real work lives in event/, practice stays in learn/.
# Ctrl+b then a number switches window:
#   0 event   work (Claude, competition mode) / serial (board Serial, logged to tools/m1-serial.log) / results (MQTT monitor)
#   1 review  live git status and diff
#   2 ask     read-only Claude for questions
#   3 broker  local MQTT broker, only when none is running yet
#   4 notes   shell in event/notes (organizer answers, wiring, calibration points)
#   5 upload  manual upload step by step
#   tools/event_workspace.sh         open, or return to the running workspace
#   tools/event_workspace.sh stop    close everything in the workspace
# The serial pane and pages 1, 3 and 5 reuse tools/m1_workspace.sh. Personal helper, listed in .git/info/exclude.
set -u

SESSION="topgun-event"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SELF="$ROOT/tools/event_workspace.sh"
M1="$ROOT/tools/m1_workspace.sh"

hold_shell() { exec "${SHELL:-/bin/zsh}"; }

show_hints() {
  tmux set-option -t "$SESSION" 'status-format[1]' '#[align=right]Ctrl+b then: 0 event | 1 review | 2 ask | 3 broker | 4 notes | 5 upload | d detach '
  tmux set-option -t "$SESSION" 'status-format[2]' '#[align=right]code: event/m1/<sketch> | notes: event/notes | upload: tools/m1_upload.sh event/m1/m1_node '
  tmux set-option -t "$SESSION" status 3
  tmux set-option -t "$SESSION" status-position top
}

run_claude() {
  if ! command -v claude >/dev/null 2>&1; then
    echo "claude not found: install the Claude Code CLI, then start again"
    return
  fi
  local mark="bash \\\"$M1\\\" mark"
  local entry='{"hooks":[{"type":"command","command":"%s %s"}]}'
  local wait_h done_h clear_h
  wait_h="$(printf "$entry" "$mark" wait)"
  done_h="$(printf "$entry" "$mark" done)"
  clear_h="$(printf "$entry" "$mark" clear)"
  claude --settings "{\"hooks\":{\"Notification\":[$wait_h],\"Stop\":[$done_h],\"UserPromptSubmit\":[$clear_h],\"PostToolUse\":[$clear_h]}}" "$@"
}

CTX="โหมดงานแข่งจริง (ไม่ใช่การฝึก): ไม่ต้องสอนหรือถามคำถามทบทวน ทำงานให้ถูกและเร็ว อธิบายสั้นๆ เฉพาะที่จำเป็นต่อการ review. งานจริงอยู่ใน event/ (อ่าน event/README.md): sketch ใน event/m1/<ชื่อ>/<ชื่อ>.ino ตั้งต้นจาก m1_node (Lab 6 MQTT) และ m1_calib (Lab 5), ข้อมูลผู้จัด/วงจรจริง/จุด calibrate ใน event/notes (local only ห้าม commit). ใช้โค้ดใน learn/m1/examples เป็นแหล่งอ้างอิง. ผล MQTT ล่าสุดอยู่ใน tools/m1-monitor.log และ Serial ล่าสุดอยู่ใน tools/m1-serial.log"

case "${1:-start}" in
  work)
    cd "$ROOT"
    run_claude -n event-work --append-system-prompt \
      "ช่องนี้คือช่องสั่งงาน: แก้โค้ด compile และ upload ด้วย tools/m1_upload.sh ได้ โดยเจ้าของงานจะ review ผ่าน permission prompt และทำ hardware เอง. $CTX"
    hold_shell ;;
  ask)
    cd "$ROOT"
    run_claude -n event-ask --permission-mode plan --append-system-prompt \
      "ช่องนี้คือช่องถามอย่างเดียว: ตอบตรงๆ จากโค้ดและเอกสาร ทีละเรื่อง ไม่ต้องเสนอแผนและห้ามแก้ไฟล์. $CTX"
    hold_shell ;;
  notes)
    cd "$ROOT/event/notes"
    echo "event/notes (local only, not on GitHub):"
    ls -1
    echo
    echo "open in VS Code: code . · see the checklist: cat ../README.md"
    hold_shell ;;
  stop)
    tmux kill-session -t "$SESSION" 2>/dev/null && echo "closed $SESSION" || echo "$SESSION is not running"
    exit 0 ;;
  start) ;;
  *)
    echo "usage: $0 [stop]" >&2
    exit 2 ;;
esac

command -v tmux >/dev/null 2>&1 || { echo "tmux not found" >&2; exit 1; }

if ! tmux has-session -t "$SESSION" 2>/dev/null; then
  need_broker=1
  (exec 3<>/dev/tcp/127.0.0.1/1883) 2>/dev/null && need_broker=0

  first="$(tmux new-session -d -P -F '#{pane_id}' -s "$SESSION" -n event -c "$ROOT" "bash '$SELF' work")"
  right="$(tmux split-window -h -P -F '#{pane_id}' -t "$first" -l 42% -c "$ROOT" "bash '$M1' serial")"
  bottom="$(tmux split-window -v -P -F '#{pane_id}' -t "$right" -l 45% -c "$ROOT" "bash '$M1' results")"
  tmux set-option -p -t "$first" @role "work"
  tmux set-option -p -t "$right" @role "serial"
  tmux set-option -p -t "$bottom" @role "results"
  tmux set-option -w -t "$SESSION:event" pane-border-status top
  tmux set-option -w -t "$SESSION:event" pane-border-format ' #{@role}#{@wait} '
  tmux set-option -t "$SESSION" window-status-format '#I:#W#{?@attn, ●,}#F'
  tmux set-option -t "$SESSION" window-status-current-format '#I:#W#{?@attn, ●,}#F'
  tmux set-option -t "$SESSION" mouse on
  tmux set-option -g allow-passthrough on 2>/dev/null
  tmux set-option -g focus-events on 2>/dev/null
  tmux set-option -s extended-keys on 2>/dev/null

  tmux new-window -d -t "$SESSION:1" -n review -c "$ROOT" "bash '$M1' review-files"
  tmux split-window -v -d -t "$SESSION:review" -l 75% -c "$ROOT" "bash '$M1' review-diff"
  tmux new-window -d -t "$SESSION:2" -n ask -c "$ROOT" "bash '$SELF' ask"
  tmux set-option -p -t "$SESSION:ask" @role "ask"
  [ "$need_broker" = 1 ] && tmux new-window -d -t "$SESSION:3" -n broker -c "$ROOT" "bash '$M1' broker"
  tmux new-window -d -t "$SESSION:4" -n notes -c "$ROOT/event/notes" "bash '$SELF' notes"
  tmux new-window -d -t "$SESSION:5" -n upload -c "$ROOT" "bash '$M1' upload"
  show_hints
  tmux select-pane -t "$first"
fi

[ "${EVENT_NO_ATTACH:-0}" = 1 ] && exit 0
if [ -n "${TMUX:-}" ]; then tmux switch-client -t "$SESSION"; else tmux attach-session -t "$SESSION"; fi
