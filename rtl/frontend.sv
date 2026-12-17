// frontend.sv - 1-bit sampler: comparator input, threshold feedback, bit-density monitor.
//
// The TLV3501 compares the antenna signal (+IN, biased to 1.65 V) with a threshold (-IN) that
// is an RC average of fb_out. fb_out repeats the latest sampled bit, so the threshold follows
// the average of +IN and the comparator sits at its switching point; RF noise then dithers the
// 1-bit samples, and the bit stream carries the antenna signal (as in the 1bitSDR project).
//
// The comparator output is sampled in the I/O-cell flip-flop (IFD1P3AZ) for the lowest jitter,
// and fb_out leaves through an I/O-cell output flip-flop (OFD1P3AZ). USE_IO_PRIMS = 0 replaces
// them with ordinary flip-flops for simulation without the Lattice library.
//
// fb_mode (set from the PC, for diagnosis): 0 normal, 1 inverted (comparator inputs swapped),
// 2 force fb low, 3 force fb high. Forcing fb low/high pushes -IN to 0 V / 3.3 V, so a working
// comparator must answer with all ones / all zeros (density 100 % / 0 %).
module frontend #(
    parameter int USE_IO_PRIMS = 1,
    parameter int WIN_BITS     = 16  // density window = 2^WIN_BITS samples (>= 8)
) (
    input  logic       clk,
    input  logic       rst,
    input  logic [1:0] fb_mode,
    input  logic       comp_pin,       // comparator output pin
    output logic       fb_pin,         // threshold feedback pin
    output logic       bit_out,        // sampled bit: 1 = +1, 0 = -1
    output logic [7:0] density         // ones in the last window, scaled to 0..255
);

  logic s_io;  // sample from the I/O flip-flop
  logic fb_d;
  always_comb begin
    unique case (fb_mode)
      2'd0:    fb_d = bit_out;
      2'd1:    fb_d = !bit_out;
      2'd2:    fb_d = 1'b0;
      default: fb_d = 1'b1;
    endcase
  end

  generate
    if (USE_IO_PRIMS != 0) begin : g_prims
      IFD1P3AZ u_in (.D(comp_pin), .SP(1'b1), .CK(clk), .Q(s_io));
      OFD1P3AZ u_fb (.D(fb_d), .SP(1'b1), .CK(clk), .Q(fb_pin));
    end else begin : g_behav
      always_ff @(posedge clk) begin
        s_io   <= comp_pin;
        fb_pin <= fb_d;
      end
    end
  endgenerate

  always_ff @(posedge clk) bit_out <= s_io;  // second register, in the fabric

  // Bit density: count ones over 2^WIN_BITS samples. A healthy front end sits near 50 % (128);
  // far from it means the bias or the feedback is wrong.
  logic [WIN_BITS-1:0] window;
  logic [WIN_BITS:0]   ones;
  always_ff @(posedge clk) begin
    if (rst) begin
      window  <= '0;
      ones    <= '0;
      density <= 8'd128;
    end else begin
      window <= window + 1'b1;
      if (window == '1) begin
        density <= ones[WIN_BITS] ? 8'd255 : ones[WIN_BITS-1 -: 8];
        ones    <= (WIN_BITS + 1)'(bit_out);
      end else begin
        ones <= ones + bit_out;
      end
    end
  end

endmodule
