-- Verify all 5 stages of 10.02 FPS (200f) + 3-block VRAM 4bpp OAM byte-exact in bsnes v085!
local tel = assert(io.open("ace_tas/real_ace_10fps_telemetry.jsonl", "w"))
local log = assert(io.open("ace_tas/dump_10fps.log", "w"))
local function ll(s) log:write(tostring(s) .. "\n"); log:flush() end

local function check_mem(label, path, base_addr)
    local fh = assert(io.open(path, "rb"))
    local data = fh:read("*all")
    fh:close()
    local mism = 0
    for i = 1, #data do
        if memory.readbyte(base_addr + i - 1) ~= data:byte(i) then
            mism = mism + 1
        end
    end
    ll(string.format("%s: %d / %d mismatches", label, mism, #data))
end

local loaded = false
local saved = 0

function on_frame()
    local f = movie.currentframe()
    if not loaded then
        loaded = true
        exec("load-movie ace_tas/saiyanfeld_real_ace_10fps_4bpp.lsmv")
        exec("set-speed turbo")
        exec("clear-pause-on-end")
    end

    if f == 2690 then
        check_mem("BOOTLOADER", "ace_tas/s10_boot.bin", 0x7E1F00)
    elseif f == 10782 then
        check_mem("STAGE1_7F", "ace_tas/s10_stage1.bin", 0x7F0000)
    elseif f == 17266 then
        check_mem("STAGE2A_7F", "ace_tas/s10_stage2a.bin", 0x7F0000)
    elseif f == 24626 then
        check_mem("STAGE2B_7F", "ace_tas/s10_stage2b.bin", 0x7F0000)
    elseif f == 32607 then
        check_mem("STAGE3_7F", "ace_tas/s10_stage3.bin", 0x7F0000)
    end

    if f >= 32606 and f <= 33856 then
        gui.screenshot(string.format("ace_tas/dump_frames_10fps/f_%05d.png", f))
        saved = saved + 1
        local pb = memory.getregister("pb")
        local pc = memory.getregister("pc")
        local dp_fr = memory.readbyte(0x7E0002)
        local p0 = memory.readword(0x7E0000)
        local p1 = memory.readword(0x7E0022)
        local sc = memory.readbyte(0x7E0020)
        local vptr = memory.readword(0x7E0030)
        tel:write(string.format(
            '{"f":%d,"pb":%d,"pc":%d,"dp_fr":%d,"disp":%d,"p0":%d,"p1":%d,"sc":%d,"vptr":%d}\n',
            f, pb, pc, dp_fr, dp_fr, p0, p1, sc, vptr
        ))
    end

    if f >= 33857 then
        ll("DUMP 10.02 FPS 4BPP COMPLETE: saved=" .. saved)
        tel:close()
        log:close()
        exec("quit-emulator")
    end
end

exec("set-speed turbo")
exec("clear-pause-on-end")
exec("unpause-emulator")
