// tb_cic_decim.sv - cic_decim against an exact model.
//  1. DC gain: constant input 100 must give 100 * 2^33 / 2^25 = 25600 at the 16-bit output.
//  2. Full-scale DC (+127 and -127): no overflow, output +/-32512.
//  3. Random input: every output within 1 LSB of an exact 64-bit CIC computed here
//     (the comb pruning may change the last bit), after the pipeline has filled.
`timescale 1ns / 1ps
module tb_cic_decim;

  logic clk = 1'b0;
  logic rst = 1'b1;
  always #10.4167 clk = !clk;

  logic signed [7:0] x = '0;
  logic signed [15:0] y;
  logic y_valid;
  logic signed [40:0] y_full;
  int errors = 0;

  cic_decim dut (.clk(clk), .rst(rst), .x(x), .y(y), .y_valid(y_valid), .y_full(y_full));

  // exact reference: integrators and combs in 64-bit, decimated by 2048
  longint ri[3], rc_in[3], rc_out[3];
  int phase = 0;
  longint ref_q[$];
  always @(posedge clk) begin
    if (!rst) begin
      ri[0] = ri[0] + x;
      ri[1] = ri[1] + ri[0];
      ri[2] = ri[2] + ri[1];
      phase++;
      if (phase == 2048) begin
        automatic longint v;
        phase = 0;
        v = ri[2];
        for (int k = 0; k < 3; k++) begin
          automatic longint d;
          d = v - rc_in[k];
          rc_in[k] = v;
          v = d;
        end
        ref_q.push_back(v);
      end
    end
  end

  // collect DUT outputs
  int got[$];
  always @(posedge clk) if (y_valid) got.push_back(y);

  task automatic run(input int n_out, input int mode, input int value);
    automatic int start = got.size();
    while (got.size() < start + n_out) begin
      @(negedge clk);
      x = (mode == 0) ? 8'(value) : 8'($urandom_range(0, 254) - 127);
    end
  endtask

  initial begin
    repeat (5) @(posedge clk);
    rst = 1'b0;
    run(12, 0, 100);
    $display("CHECK DC gain: input 100 -> %0d (expect 25600)", got[got.size()-1]);
    if (got[got.size()-1] != 25600) errors++;
    run(12, 0, 127);
    $display("CHECK +full scale: %0d (expect 32512)", got[got.size()-1]);
    if (got[got.size()-1] != 32512) errors++;
    run(12, 0, -127);
    $display("CHECK -full scale: %0d (expect -32512)", got[got.size()-1]);
    if (got[got.size()-1] != -32512) errors++;
    // random: compare against the reference. Find the DUT latency (in output samples) first.
    begin
      automatic int base = got.size();
      automatic int rbase = ref_q.size();
      automatic int lat, bad = 0, best_bad = 1 << 30, best_lat = -1;
      run(60, 1, 0);
      for (lat = 0; lat < 6; lat++) begin
        bad = 0;
        for (int k = 10; k < 50; k++) begin
          automatic longint r = ref_q[rbase + k - lat];
          automatic int expect_y = int'((r + (64'sd1 <<< 24)) >>> 25);
          if (got[base + k] - expect_y > 1 || expect_y - got[base + k] > 1) bad++;
        end
        if (bad < best_bad) begin
          best_bad = bad;
          best_lat = lat;
        end
      end
      $display("CHECK random input: %0d of 40 outputs off by more than 1 LSB (latency %0d)",
               best_bad, best_lat);
      if (best_bad != 0) errors++;
    end
    $display("RESULT: %s", errors == 0 ? "PASS" : "FAIL");
    $finish;
  end

endmodule
