# build.tcl - one Radiant build of the AM radio (Synplify Pro synthesis, map, place and route,
# bitstream). The Makefile runs it as:  radiantc.exe scripts/build.tcl
# and passes its settings in environment variables:
#
#   MILESTONE  0..6      which milestone build (top-level parameter MILESTONE)
#   FREQ_KHZ   530..1700 power-on station (top-level parameter DEFAULT_KHZ)
#   USE_FIR    0 | 1     FIR channel filter (top-level parameter USE_FIR)
#   FB_INVERT  0 | 1     comparator feedback polarity (top-level parameter FB_INVERT)
#   USE_HSOSC  0 | 1     bench test: internal oscillator instead of the PLL (parameter USE_HSOSC)
#   STAGE      synth | pnr | bit   how far to run (default bit)
#
# Output: build/m<MILESTONE>/  (a normal Radiant project; open am_radio.rdf in the Radiant GUI)
#         build/m<MILESTONE>/impl_1/am_radio_impl_1.bin   the bitstream

proc env_or {name default} {
  if {[info exists ::env($name)] && $::env($name) ne ""} { return $::env($name) }
  return $default
}

set root      [file normalize [file join [file dirname [info script]] ..]]
set milestone [env_or MILESTONE 0]
set freq_khz  [env_or FREQ_KHZ 1290]
set use_fir   [env_or USE_FIR 0]
set fb_invert [env_or FB_INVERT 0]
set use_hsosc [env_or USE_HSOSC 0]
set stage     [env_or STAGE bit]
set out       [file join $root build m$milestone]

# RTL files from rtl/files.f (skip blank lines and # comments)
set srcs {}
set fh [open [file join $root rtl files.f] r]
foreach line [split [read $fh] "\n"] {
  set line [string trim $line]
  if {$line eq "" || [string index $line 0] eq "#"} continue
  lappend srcs [file join $root $line]
}
close $fh

# Start from a clean project every time, so the build depends only on the sources.
file delete -force $out
file mkdir $out
cd $out

prj_create -name am_radio -impl impl_1 -dev iCE40UP5K-SG48I \
    -performance "High-Performance_1.2V" -synthesis "synplify"
foreach f $srcs { prj_add_source $f }
prj_add_source [file join $root constraints upduino3.sdc]
prj_add_source [file join $root constraints upduino3.pdc]
prj_set_top_module top
prj_set_impl_opt -impl impl_1 HDL_PARAM \
    "MILESTONE=$milestone;DEFAULT_KHZ=$freq_khz;USE_FIR=$use_fir;FB_INVERT=$fb_invert;USE_HSOSC=$use_hsosc"
# $readmemh paths in the RTL are relative to the repository root
prj_set_impl_opt -impl impl_1 {include path} $root
# Synplify cannot see through the PLL black box, so it optimizes the 48 MHz clock for this
# global target (default 200 MHz). 60 MHz leaves margin over the 55 MHz goal; Radiant's own
# timing analysis still checks against the real 48 MHz (see constraints/upduino3.sdc).
prj_set_strategy_value -strategy Strategy1 syn_frequency=60
prj_save

puts "=== am_radio: MILESTONE=$milestone DEFAULT_KHZ=$freq_khz USE_FIR=$use_fir FB_INVERT=$fb_invert USE_HSOSC=$use_hsosc STAGE=$stage"
prj_run_synthesis
if {$stage ne "synth"} {
  prj_run_map
  prj_run_par
  if {$stage eq "bit"} {
    prj_run_bitstream
  }
}
prj_save
prj_close
puts "=== am_radio: done ($stage)"
