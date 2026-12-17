// dc_agc.sv - carrier level, DC removal and automatic gain control for the envelope.
//
// The envelope of an AM station is carrier * (1 + m(t)). Its slow average is the carrier level;
// subtracting it leaves the audio m(t) scaled by the carrier.
//   avg   <= avg + (mag - avg) / 2^AVG_SHIFT    (one-pole low-pass, ~3.6 Hz at 23.4 kHz for 10)
//   audio  = mag - avg
// The AGC divides by the carrier level in 6 dB steps: with p the position of avg's leading one,
// audio * 2^13 / 2^p puts a carrier of any strength at about 2^13, so 100 % modulation swings
// about +/-8192..16384. The result is saturated to 16 bits (clip pulses when it saturates).
module dc_agc #(
    parameter int unsigned AVG_SHIFT = 10
) (
    input  logic               clk,
    input  logic               rst,
    input  logic        [15:0] mag,
    input  logic               mag_valid,
    output logic signed [15:0] audio,
    output logic               audio_valid,
    output logic        [15:0] carrier,   // carrier level (avg)
    output logic               clip
);

  localparam int unsigned AW = 16 + AVG_SHIFT;

  logic [AW-1:0] acc;  // avg * 2^AVG_SHIFT
  logic signed [16:0] diff;
  logic [3:0] p;  // leading-one position of avg
  logic signed [29:0] shifted;
  logic v1, v2;

  assign carrier = acc[AW-1:AVG_SHIFT];

  function automatic logic [3:0] lead_one(input logic [15:0] v);
    lead_one = 4'd0;
    for (int k = 0; k < 16; k++) if (v[k]) lead_one = 4'(k);
  endfunction

  always_ff @(posedge clk) begin
    if (rst) begin
      acc         <= '0;
      v1          <= 1'b0;
      v2          <= 1'b0;
      audio       <= '0;
      audio_valid <= 1'b0;
      clip        <= 1'b0;
    end else begin
      // stage 1: update the carrier average, remove it, measure the gain
      v1 <= mag_valid;
      if (mag_valid) begin
        acc  <= acc + AW'(mag) - AW'(carrier);
        diff <= $signed({1'b0, mag}) - $signed({1'b0, carrier});
        p    <= lead_one(carrier);
      end
      // stage 2: audio * 2^13 / 2^p
      v2 <= v1;
      if (v1) shifted <= (30'(diff) <<< 13) >>> p;
      // stage 3: saturate to 16 bits
      audio_valid <= v2;
      clip        <= 1'b0;
      if (v2) begin
        if (shifted > 30'sd32767) begin
          audio <= 16'sd32767;
          clip  <= 1'b1;
        end else if (shifted < -30'sd32768) begin
          audio <= -16'sd32768;
          clip  <= 1'b1;
        end else begin
          audio <= 16'(shifted);
        end
      end
    end
  end

endmodule
