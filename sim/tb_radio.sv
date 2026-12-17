// tb_radio.sv - end-to-end check of radio_core with a modelled comparator front end.
//
//   v_plus  = 1.65 + A (1 + 0.5 sin(2 pi 1 kHz t)) cos(2 pi f_rf t) + noise   (AM station)
//   v_minus = RC average of fb (tau = 2.2 us), as the 10 k / 220 pF network does
//   comp    = v_plus > v_minus
// The decoded audio goes to sim/out/audio.csv; scripts/analyze.py checks for the 1 kHz tone.
// Plusargs: +ADJ=1 adds a second, equal station 10 kHz up (adjacent-channel test).
`timescale 1ns / 1ps
module tb_radio;

  localparam real F_CLK = 48.0e6;
  localparam real T_CLK = 1.0e9 / F_CLK;  // ns
  localparam real F_RF = 1290.0e3;
  localparam real A = 0.05;       // station amplitude at +IN, volts
  localparam real NOISE = 0.05;   // noise rms, volts
  localparam real TAU = 2.2e-6;
  localparam real SIM_MS = 40.0;

  logic clk = 1'b0;
  logic rst = 1'b1;
  always #(T_CLK / 2) clk = !clk;

  logic comp = 1'b0, fb, test_pin, audio_pin;
  logic [7:0] tx_data;
  logic tx_valid;
  logic [15:0] carrier;
  logic [7:0] density;
  logic clip, test_on, audio_valid;
  logic signed [15:0] audio;
  logic [31:0] tw;

  radio_core #(.USE_IO_PRIMS(0), .AVG_SHIFT(6)) dut (
      .clk(clk), .rst(rst), .comp_pin(comp), .fb_pin(fb), .test_pin(test_pin),
      .audio_pin(audio_pin), .test_en(1'b0), .meter(24'd0), .link_rx_data(8'h00), .link_rx_valid(1'b0),
      .link_tx_data(tx_data), .link_tx_valid(tx_valid), .link_tx_ready(1'b1),
      .carrier(carrier), .density(density), .clip(clip), .test_on(test_on), .audio(audio),
      .audio_valid(audio_valid), .tw(tw)
  );

  // comparator and feedback RC, evaluated once per clock
  real t = 0.0, v_minus = 1.65, v_plus;
  int adj = 0;
  int seed = 7;
  always @(negedge clk) begin
    real env, n;
    t   = t + T_CLK * 1e-9;
    env = A * (1.0 + 0.5 * $sin(2.0 * 3.14159265358979 * 1.0e3 * t));
    n   = NOISE * $itor($dist_normal(seed, 0, 1000)) / 1000.0;
    v_plus = 1.65 + env * $cos(2.0 * 3.14159265358979 * F_RF * t) + n;
    if (adj) v_plus = v_plus + A * $cos(2.0 * 3.14159265358979 * (F_RF + 10.0e3) * t);
    v_minus = v_minus + ((fb ? 3.3 : 0.0) - v_minus) * (T_CLK * 1e-9 / TAU);
    comp = (v_plus > v_minus);
  end

  int fd, n_samples = 0;
  always @(posedge clk) begin
    if (audio_valid) begin
      $fdisplay(fd, "%0d,%0d,%0d", audio, carrier, density);
      n_samples++;
    end
  end

  initial begin
    if ($value$plusargs("ADJ=%d", adj)) $display("INFO adjacent station at +10 kHz: %0d", adj);
    fd = $fopen("sim/out/audio.csv", "w");
    $fdisplay(fd, "audio,carrier,density");
    repeat (20) @(posedge clk);
    rst = 1'b0;
    #(SIM_MS * 1.0e6);
    $fclose(fd);
    $display("INFO %0d audio samples, carrier %0d, density %0d/255, tw %0d", n_samples, carrier,
             density, tw);
    // The tone itself is judged by scripts/analyze.py; here only check that audio flowed and
    // the front-end loop settled near 50 %.
    $display("RESULT: %s", (n_samples > 800 && density > 64 && density < 192) ? "PASS" : "FAIL");
    $finish;
  end

endmodule
