// radio_core.sv - the receiver: 1-bit front end -> NCO/mixer -> CIC -> CORDIC -> DC/AGC,
// plus the self-test transmitter, the optional speaker DAC and the PC link framing.
//
//   comparator --> frontend --bit--> mixer --I,Q (8 b, 48 MHz)--> cic_decim x2 --16 b,
//                  23.4 kHz--> cordic_mag --|v|--> dc_agc --audio--> pc_link --> PC app
//                                                                   \-> sd_dac --> speaker pin
// The tuning word starts at DEFAULT_TW and the PC app can replace it ('T' command).
module radio_core #(
    parameter logic [31:0] DEFAULT_TW   = 32'd115_427_257,  // 1290 kHz
    parameter int          FB_INVERT    = 0,
    parameter int          USE_IO_PRIMS = 1,
    parameter int unsigned AVG_SHIFT    = 10
) (
    input  logic               clk,
    input  logic               rst,
    // pins
    input  logic               comp_pin,
    output logic               fb_pin,
    output logic               test_pin,
    output logic               audio_pin,
    input  logic               test_en,        // test jumper fitted
    input  logic        [23:0] meter,          // clock meter (see pc_link.sv)
    // PC link (UART byte interface)
    input  logic        [7:0]  link_rx_data,
    input  logic               link_rx_valid,
    output logic        [7:0]  link_tx_data,
    output logic               link_tx_valid,
    input  logic               link_tx_ready,
    // status, for the LED and testbenches
    output logic        [15:0] carrier,
    output logic        [7:0]  density,
    output logic               clip,
    output logic               test_on,
    output logic signed [15:0] audio,
    output logic               audio_valid,
    output logic        [31:0] tw
);

  logic bit_s;
  logic signed [7:0] nco_sin, nco_cos, mix_i, mix_q;
  logic signed [15:0] bb_i, bb_q;
  logic bb_valid, bb_q_valid;
  logic [15:0] mag;
  logic mag_valid;
  logic [31:0] tw_cmd;
  logic tw_cmd_valid, test_cmd, test_cmd_valid, test_pc;
  logic [1:0] fb_cmd, fb_mode;
  logic fb_cmd_valid;
  logic [2:0] bias_cmd, bias_level;
  logic bias_cmd_valid;

  // tuning word and test-transmitter control from the PC
  always_ff @(posedge clk) begin
    if (rst) begin
      tw      <= DEFAULT_TW;
      test_pc <= 1'b0;
      fb_mode <= {1'b0, FB_INVERT[0]};
      bias_level <= 3'd0;
    end else begin
      if (bias_cmd_valid) bias_level <= bias_cmd;
      if (tw_cmd_valid) tw <= tw_cmd;
      if (fb_cmd_valid) fb_mode <= fb_cmd;
      if (test_cmd_valid) test_pc <= test_cmd;
    end
  end
  assign test_on = test_en || test_pc;

  frontend #(.USE_IO_PRIMS(USE_IO_PRIMS)) u_frontend (
      .clk(clk), .rst(rst), .fb_mode(fb_mode), .comp_pin(comp_pin), .fb_pin(fb_pin), .bit_out(bit_s),
      .density(density)
  );

  nco u_nco (.clk(clk), .rst(rst), .tw(tw), .sin_o(nco_sin), .cos_o(nco_cos));

  mixer u_mixer (
      .clk(clk), .b(bit_s), .sin_i(nco_sin), .cos_i(nco_cos), .i_o(mix_i), .q_o(mix_q)
  );

  cic_decim u_cic_i (
      .clk(clk), .rst(rst), .x(mix_i), .y(bb_i), .y_valid(bb_valid), .y_full()
  );
  cic_decim u_cic_q (
      .clk(clk), .rst(rst), .x(mix_q), .y(bb_q), .y_valid(bb_q_valid), .y_full()
  );

  cordic_mag u_cordic (
      .clk(clk), .rst(rst), .i_in(bb_i), .q_in(bb_q), .start(bb_valid), .mag(mag),
      .mag_valid(mag_valid)
  );

  dc_agc #(.AVG_SHIFT(AVG_SHIFT)) u_agc (
      .clk(clk), .rst(rst), .mag(mag), .mag_valid(mag_valid), .audio(audio),
      .audio_valid(audio_valid), .carrier(carrier), .clip(clip)
  );

  test_tx #(.USE_IO_PRIMS(USE_IO_PRIMS)) u_test_tx (
      .clk(clk), .rst(rst), .tw(tw), .enable(test_on), .idle_level(bias_level), .pin(test_pin)
  );

  sd_dac #(.USE_IO_PRIMS(USE_IO_PRIMS)) u_sd_dac (
      .clk(clk), .rst(rst), .audio(audio), .pin(audio_pin)
  );

  pc_link u_pc_link (
      .clk(clk), .rst(rst), .audio(audio), .audio_valid(audio_valid), .carrier(carrier),
      .density(density), .clip(clip), .test_on(test_on), .meter(meter), .tw_cmd(tw_cmd),
      .tw_cmd_valid(tw_cmd_valid), .test_cmd(test_cmd), .test_cmd_valid(test_cmd_valid),
      .fb_cmd(fb_cmd), .fb_cmd_valid(fb_cmd_valid), .bias_cmd(bias_cmd),
      .bias_cmd_valid(bias_cmd_valid),
      .rx_data(link_rx_data), .rx_valid(link_rx_valid), .tx_data(link_tx_data),
      .tx_valid(link_tx_valid), .tx_ready(link_tx_ready)
  );

endmodule
