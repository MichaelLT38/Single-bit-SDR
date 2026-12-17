// test_tx.sv - built-in AM test transmitter for checking the receiver without a station.
//
// A second phase accumulator runs at the tuning word, so its MSB is a square-wave carrier at
// exactly the tuned frequency. A 1 kHz square wave (24,000 clocks per half period at 48 MHz)
// switches it on and off: 100 % AM. Through R5 (100 k) into +IN this is a weak local signal.
// Output is registered and low when disabled. Never connect an antenna to this pin.
module test_tx #(
    parameter int USE_IO_PRIMS = 1
) (
    input  logic        clk,
    input  logic        rst,
    input  logic [31:0] tw,
    input  logic        enable,
    output logic        pin
);

  localparam int unsigned HALF = 24_000;  // 1 kHz at 48 MHz

  logic [31:0] acc;
  logic [15:0] gate_count;  // HALF-2 down to -1; the sign bit marks the end (short timing path)
  logic gate, d;

  always_ff @(posedge clk) begin
    if (rst) begin
      acc        <= '0;
      gate_count <= 16'(HALF - 2);
      gate       <= 1'b0;
    end else begin
      acc <= acc + tw;
      if (gate_count[15]) begin
        gate_count <= 16'(HALF - 2);
        gate       <= !gate;
      end else begin
        gate_count <= gate_count - 1'b1;
      end
    end
    d <= enable && gate && acc[31];
  end

  generate
    if (USE_IO_PRIMS != 0) begin : g_prims
      OFD1P3AZ u_out (.D(d), .SP(1'b1), .CK(clk), .Q(pin));
    end else begin : g_behav
      always_ff @(posedge clk) pin <= d;
    end
  endgenerate

endmodule
