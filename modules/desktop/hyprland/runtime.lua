local M = {}

local function shell_quote(text)
  return "'" .. (tostring(text):gsub("'", "'\\''")) .. "'"
end

function M.launch(command)
  return "uwsm-app -- " .. command
end

function M.notify(title, message)
  hl.exec_cmd(M.launch(
    "notify-send --app-name=Hyprland --expire-time=3000 "
      .. shell_quote(title) .. " " .. shell_quote(message)
  ))
end

function M.on_events(events, callback)
  for _, event in ipairs(events) do
    hl.on(event, callback)
  end
end

local function is_positive_finite(value)
  return type(value) == "number" and value > 0 and value < math.huge
end

local function logical_size(monitor)
  if not monitor or not is_positive_finite(monitor.scale) then return end
  if not (is_positive_finite(monitor.width) and is_positive_finite(monitor.height)) then return end
  return monitor.width / monitor.scale, monitor.height / monitor.scale
end

function M.center_cursor(monitor)
  local width, height = logical_size(monitor)
  if not width then return end
  if type(monitor.x) ~= "number" or type(monitor.y) ~= "number" then return end

  hl.dispatch(hl.dsp.cursor.move({
    x = monitor.x + width / 2,
    y = monitor.y + height / 2,
  }))
end

local function float_window_centered(window)
  local logical_width, logical_height = logical_size(hl.get_active_monitor() or window.monitor)
  if not logical_width then return end

  local width = math.floor(logical_width * 0.75)
  local height = math.floor(logical_height * 0.75)
  if not (is_positive_finite(width) and is_positive_finite(height)) then return end

  hl.dispatch(hl.dsp.window.float({ action = "enable", window = window }))
  if not window.floating then return end

  hl.dispatch(hl.dsp.window.resize({ x = width, y = height, window = window }))
  hl.dispatch(hl.dsp.window.center({ window = window }))
end

function M.toggle_float()
  local window = hl.get_active_window()
  if not window or (window.fullscreen or 0) ~= 0 then return end
  if not window.floating then
    float_window_centered(window)
    return
  end

  -- Unpin while still floating; never tile if unpinning failed.
  if window.pinned then
    hl.dispatch(hl.dsp.window.pin({ action = "disable", window = window }))
    if window.pinned then return end
  end
  hl.dispatch(hl.dsp.window.float({ action = "disable", window = window }))
end

local function active_layout()
  local workspace = hl.get_active_special_workspace() or hl.get_active_workspace()
  return workspace and workspace.tiled_layout
end

-- Hyprland sends layout messages to the active layout, even when incompatible.
function M.layout_msg(layout, message)
  return function()
    if active_layout() == layout then
      hl.dispatch(hl.dsp.layout(message))
    end
  end
end

function M.watch_layout()
  local current
  local function update()
    local action = active_layout() == "scrolling" and "scroll_move" or "workspace"
    if action == current then return end
    -- Native gestures cannot share a binding.
    if current then
      hl.gesture({ fingers = 3, direction = "horizontal", action = "unset" })
    end
    hl.gesture({ fingers = 3, direction = "horizontal", action = action })
    current = action
  end
  update()
  M.on_events({
    "hyprland.start", "config.reloaded", "config.props_refreshed",
    "monitor.focused", "workspace.active", "workspace.special_active", "window.active",
  }, update)
end

function M.game_mode(settings)
  local enabled = false
  return function()
    enabled = not enabled
    if enabled then
      hl.config(settings)
      M.notify("Gamemode", "Animations and blur disabled")
    else
      hl.dispatch(hl.dsp.reload_config())
      M.notify("Gamemode", "Default settings restored")
    end
  end
end

function M.zoom(factor)
  return function()
    local value = 1
    if factor then
      local current = hl.get_config("cursor.zoom_factor") or 1
      value = math.floor(math.max(1, math.min(10, current * factor)) * 100 + 0.5) / 100
    end
    hl.config({ cursor = { zoom_factor = value } })
  end
end

return M
