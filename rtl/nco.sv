// nco.sv - numerically controlled oscillator: sine and cosine at the tuned frequency.
//
// A 32-bit phase accumulator adds the tuning word every clock, so the output frequency is
// f = tw * f_clk / 2^32. The top 8 phase bits index a 256-entry sine table (sin_lut_pkg);
// cosine reads the same table a quarter period (64 entries) ahead. Outputs are registered.
module nco #(
    parameter int PW = 32  // phase accumulator width (>= 8); smaller only for teaching builds
) (
    input  logic               clk,
    input  logic               rst,
    input  logic      [PW-1:0] tw,
    output logic signed [7:0]  sin_o,
    output logic signed [7:0]  cos_o
);

  import sin_lut_pkg::*;

  logic [PW-1:0] phase;
  logic [7:0] idx;

  always_ff @(posedge clk) begin
    if (rst) phase <= '0;
    else phase <= phase + tw;
    idx   <= phase[PW-1 -: 8];
    sin_o <= sin_lut(idx);
    cos_o <= sin_lut(idx + 8'd64);
  end

endmodule
