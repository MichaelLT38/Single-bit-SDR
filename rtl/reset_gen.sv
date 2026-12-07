// reset_gen.sv - power-on reset for the 48 MHz domain.
//
// rst stays high until the PLL reports lock, then for 2^HOLD_BITS more clocks (2^16 clocks is
// about 1.4 ms at 48 MHz), so everything starts from a known state on a stable clock.
// If lock drops, reset is asserted again.
//
// The PLL's LOCK output is not synchronous to clk, so it passes through two flip-flops first.
module reset_gen #(
    parameter int unsigned HOLD_BITS = 16
) (
    input  logic clk,
    input  logic locked,  // from the PLL, asynchronous
    output logic rst      // synchronous, active high
);

  logic [1:0] lock_sync;
  logic [HOLD_BITS:0] count;  // MSB set = hold time over

  always_ff @(posedge clk) begin
    lock_sync <= {lock_sync[0], locked};
    if (!lock_sync[1]) begin
      count <= '0;
    end else if (!count[HOLD_BITS]) begin
      count <= count + 1'b1;
    end
  end

  // iCE40 flip-flops power up at 0, so count starts at 0 and rst is high from configuration
  // onward. (A registered rst would power up low and release reset for one clock.)
  assign rst = !count[HOLD_BITS];

endmodule
