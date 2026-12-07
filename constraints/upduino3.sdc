# upduino3.sdc - timing constraints.
#
# The 12 MHz board oscillator on gpio_20.
create_clock -name {clk_12m} -period 83.333 [get_ports clk_12m]

# The 48 MHz system clock from the PLL needs no line here:
#  - Radiant's timing analysis derives it from the PLL settings ("create_generated_clock
#    -name {clk} ... -multiply_by 4" in the .twr report) and checks every path against 48 MHz.
#  - Synplify Pro sees the PLL as a black box and cannot follow a clock through it, so it
#    treats the PLL output as an "inferred clock" and optimizes it for the global target
#    frequency instead. scripts/build.tcl sets that target (syn_frequency) to 60 MHz, a margin
#    over the 55 MHz goal.
