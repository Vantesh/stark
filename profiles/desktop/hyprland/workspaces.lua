local H = require("runtime")
local layout = require("displays")
local monitors, music = layout.monitors, layout.music
local show_desktop = require("show_desktop")

local SECONDARY_WORKSPACE = layout.secondaryWorkspace
local PRIMARY_WORKSPACE = layout.primaryWorkspace
local PLACEMENT_DELAY = 100

local function get_monitors()
  return hl.get_monitor(monitors.primary), hl.get_monitor(monitors.secondary)
end

local primary, secondary = get_monitors()
local dual_display = primary ~= nil and secondary ~= nil
local placement_rules = {}

for _, options in ipairs(layout.placementRules) do
  options.enabled = dual_display
  placement_rules[#placement_rules + 1] = hl.workspace_rule(options)
end

if music then
  layout.musicRule.enabled = dual_display
  placement_rules[#placement_rules + 1] = hl.window_rule(layout.musicRule)
end

local function update_rules(connected)
  if connected == dual_display then return end

  dual_display = connected

  for _, rule in ipairs(placement_rules) do
    rule:set_enabled(connected)
  end
end

local function focus_workspace(selector)
  if not selector then return end
  local workspace = hl.get_workspace(selector)
  -- Avoid toggling back when workspace_back_and_forth is enabled.
  if workspace and workspace == hl.get_active_workspace() then return end
  hl.dispatch(hl.dsp.focus({ workspace = workspace or selector }))
end

local function move_workspaces(primary, secondary)
  for _, workspace in ipairs(hl.get_workspaces() or {}) do
    local id = workspace.id
    local managed = id and id >= PRIMARY_WORKSPACE and id <= SECONDARY_WORKSPACE
    if managed and (workspace.monitor == primary or workspace.monitor == secondary) then
      local target = id == SECONDARY_WORKSPACE and secondary or primary

      if workspace.monitor ~= target then
        hl.dispatch(hl.dsp.workspace.move({
          workspace = workspace,
          monitor = target,
        }))
      end
    end
  end
end

local function move_music()
  for _, window in ipairs(hl.get_windows() or {}) do
    local is_music = window.class == music
    local workspace = window.workspace

    if is_music and workspace and workspace.id ~= SECONDARY_WORKSPACE then
      hl.dispatch(hl.dsp.window.move({
        window = window,
        workspace = tostring(SECONDARY_WORKSPACE),
        follow = false,
      }))
    end
  end
end

local function place_workspaces(starting)
  local primary, secondary = get_monitors()
  update_rules(primary ~= nil and secondary ~= nil)
  if not dual_display then return end

  local previous_workspace = hl.get_active_workspace()

  move_workspaces(primary, secondary)
  if music then move_music() end

  if not show_desktop.is_desktop_workspace(secondary.active_special_workspace) then
    secondary:set_workspace(tostring(SECONDARY_WORKSPACE))
  end

  focus_workspace(previous_workspace)

  if starting then
    hl.dispatch(hl.dsp.focus({ monitor = primary }))
    focus_workspace(PRIMARY_WORKSPACE)
    H.center_cursor(primary)
    -- Config reloads cancel Lua timers; keep the login delay outside them.
    if music then hl.exec_cmd("sleep 5 && exec " .. H.launch(music)) end
  end
end

local pending, starting = false, false
local function schedule_placement()
  if pending then return end
  pending = true
  hl.timer(function()
    local login = starting
    pending, starting = false, false
    place_workspaces(login)
  end, { timeout = PLACEMENT_DELAY, type = "oneshot" })
end

H.on_events({ "monitor.layout_changed", "workspace.created" }, function(workspace)
  if not show_desktop.is_desktop_workspace(workspace) then schedule_placement() end
end)

hl.on("hyprland.start", function()
  starting = true
  schedule_placement()
end)
