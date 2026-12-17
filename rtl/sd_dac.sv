// sd_dac.sv - first-order sigma-delta DAC (optional speaker output).
//
// Converts 16-bit signed audio to offset binary and adds it into a 16-bit accumulator every
// clock; the carry is the output bit. Its average density equals the audio level, and an RC
// low-pass (1 k, 22 nF) on the pin recovers the analog signal. The PC app plays the audio
// too, so this pin is only needed for a speaker.
module sd_dac #(
    parameter int USE_IO_PRIMS = 1
) (
    input  logic               clk,
    input  logic               rst,
    input  logic signed [15:0] audio,
    output logic               pin
);

  logic [15:0] acc;
  logic carry;

  always_ff @(posedge clk) begin
    if (rst) begin
      acc   <= '0;
      carry <= 1'b0;
    end else begin
      {carry, acc} <= {1'b0, acc} + {1'b0, audio ^ 16'h8000};  // offset binary
    end
  end

  generate
    if (USE_IO_PRIMS != 0) begin : g_prims
      OFD1P3AZ u_out (.D(carry), .SP(1'b1), .CK(clk), .Q(pin));
    end else begin : g_behav
      always_ff @(posedge clk) pin <= carry;
    end
  endgenerate

endmodule
