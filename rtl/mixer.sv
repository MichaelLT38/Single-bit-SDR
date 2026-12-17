// mixer.sv - quadrature down-conversion of the 1-bit stream.
//
// The input bit b stands for x = +1 (b = 1) or x = -1 (b = 0). Multiplying by e^(-j w t) gives
//   I = x * cos,   Q = -x * sin
// so no multiplier is needed: just pass or negate the NCO outputs. The station at the tuned
// frequency lands at 0 Hz (baseband). Outputs are registered.
module mixer #(
    parameter int W = 8  // sample width (the NCO's); smaller only for teaching builds
) (
    input  logic                clk,
    input  logic                b,
    input  logic signed [W-1:0] sin_i,
    input  logic signed [W-1:0] cos_i,
    output logic signed [W-1:0] i_o,
    output logic signed [W-1:0] q_o
);

  always_ff @(posedge clk) begin
    i_o <= b ? cos_i : -cos_i;  // NCO values are symmetric (never the most negative code), so negation cannot overflow
    q_o <= b ? -sin_i : sin_i;
  end

endmodule
