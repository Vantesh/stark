local M = {}
local H = require("runtime")
local monitors = require("displays").monitors
local wake_settings

local function notify(message)
  H.notify("Movie mode", message)
end

local function suspend_input_wake()
  if not wake_settings then
    wake_settings = {
      mouse_move_enables_dpms = hl.get_config("misc.mouse_move_enables_dpms"),
      key_press_enables_dpms = hl.get_config("misc.key_press_enables_dpms"),
    }
  end
  hl.config({ misc = { mouse_move_enables_dpms = false, key_press_enables_dpms = false } })
end

local function restore()
  local secondary = hl.get_monitor(monitors.secondary)
  if secondary and secondary.dpms_status == false then
    hl.dispatch(hl.dsp.dpms({ monitor = secondary, action = "on" }))
  end
  if wake_settings then
    hl.config({ misc = wake_settings })
    wake_settings = nil
  end
end

function M.toggle()
  local secondary = hl.get_monitor(monitors.secondary)
  if not secondary then return end

  -- Use the actual power state so toggling still works after a config reload.
  if secondary.dpms_status == false then
    restore()
    notify("Off: secondary display restored")
    return
  end

  local primary = hl.get_monitor(monitors.primary)
  if not primary then return end

  hl.dispatch(hl.dsp.dpms({ monitor = primary, action = "on" }))
  hl.dispatch(hl.dsp.focus({ monitor = primary }))
  H.center_cursor(primary)
  suspend_input_wake()
  hl.dispatch(hl.dsp.dpms({ monitor = secondary, action = "off" }))
  notify("On: secondary display off, primary focused")
end

-- Restore input wake even when the powered-down monitor was unplugged.
hl.on("monitor.removed", function(monitor)
  if monitor and (monitor.name == monitors.primary or monitor.name == monitors.secondary) then
    restore()
  end
end)

hl.on("config.reloaded", function()
  -- Capture the freshly loaded settings, not those from before the reload.
  wake_settings = nil
  local secondary = hl.get_monitor(monitors.secondary)
  local primary = hl.get_monitor(monitors.primary)
  if secondary and secondary.dpms_status == false and primary and primary.dpms_status then
    suspend_input_wake()
  end
end)

return M
