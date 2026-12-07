// pll_48m.sv - 12 MHz board oscillator to the 48 MHz system clock.
//
// Radiant's iCE40UP PLL primitive is PLL_B (the open-source tools call it SB_PLL40_CORE).
// With SIMPLE feedback:
//   VCO = f_ref * (DIVF+1) / (DIVR+1) = 12 MHz * 64 / 1 = 768 MHz   (limit 533..1066 MHz)
//   out = VCO / 2^DIVQ               = 768 MHz / 16    = 48 MHz    (limit 16..275 MHz)
//   PFD = f_ref / (DIVR+1)           = 12 MHz                      (limit 10..133 MHz)
// FILTER_RANGE 1 is the loop-filter setting for a 12 MHz PFD.
//
// The reference arrives on gpio_20, which the on-board oscillator reaches only when jumper R16
// is shorted. Fallback if Radiant cannot route gpio_20 to the PLL: jumper the 12 MHz header pin
// to gpio_35 (the PLL's dedicated input pin) and move clk_12m to site 35 in the .pdc.
module pll_48m (
    input  logic clk_ref,  // 12 MHz from the board oscillator
    output logic clk,      // 48 MHz on a global clock net
    output logic locked    // high once the PLL has locked (asynchronous to clk)
);

  logic feedback;

  PLL_B #(
      .FEEDBACK_PATH             ("SIMPLE"),
      .DIVR                      ("0"),
      .DIVF                      ("63"),
      .DIVQ                      ("4"),
      .FILTER_RANGE              ("1"),
      // The primitive's default is "SHIFTREG_0deg" (the quadrature divider), which would
      // divide the output by 4 more. GENCLK is the plain divided VCO.
      .PLLOUT_SELECT_PORTA       ("GENCLK"),
      .PLLOUT_SELECT_PORTB       ("GENCLK"),
      .FREQUENCY_PIN_REFERENCECLK("12.0")
  ) u_pll (
      .REFERENCECLK (clk_ref),
      .FEEDBACK     (feedback),  // SIMPLE mode: internal feedback, as Radiant's PLL IP wires it
      .DYNAMICDELAY7(1'b0),
      .DYNAMICDELAY6(1'b0),
      .DYNAMICDELAY5(1'b0),
      .DYNAMICDELAY4(1'b0),
      .DYNAMICDELAY3(1'b0),
      .DYNAMICDELAY2(1'b0),
      .DYNAMICDELAY1(1'b0),
      .DYNAMICDELAY0(1'b0),
      .BYPASS       (1'b0),
      .RESET_N      (1'b1),
      .SCLK         (1'b0),
      .SDI          (1'b0),
      .LATCH        (1'b0),
      .INTFBOUT     (feedback),
      .OUTCORE      (),
      .OUTGLOBAL    (clk),
      .OUTCOREB     (),
      .OUTGLOBALB   (),
      .SDO          (),
      .LOCK         (locked)
  );

endmodule
