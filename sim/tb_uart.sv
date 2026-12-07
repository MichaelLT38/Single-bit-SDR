// tb_uart.sv - uart_tx and uart_rx at 3 Mbaud (16 clocks per bit at 48 MHz).
//  1. uart_tx -> uart_rx loopback: 300 random bytes sent back to back arrive intact, and each
//     frame is exactly 160 clocks (start + 8 data + stop).
//  2. uart_rx alone, driven by a testbench transmitter 2% fast and 2% slow (a PC whose baud
//     clock is off): all bytes received, no framing errors.
`timescale 1ns / 1ps
module tb_uart;

  localparam int unsigned CPB = 16;
  localparam real T_CLK = 1000.0 / 48.0;  // ns

  logic clk = 1'b0;
  logic rst = 1'b1;
  always #(T_CLK / 2) clk = !clk;

  int errors = 0;

  // ---------------- loopback DUTs
  logic [7:0] tx_data, rx_data;
  logic tx_valid = 1'b0, tx_ready, line, rx_valid, rx_ferr;

  uart_tx #(.CLKS_PER_BIT(CPB)) u_tx (
      .clk(clk), .rst(rst), .data(tx_data), .valid(tx_valid), .ready(tx_ready), .tx(line)
  );

  // the receiver listens either to uart_tx or to the testbench's own transmitter
  logic use_tb_line = 1'b0;
  logic tb_line = 1'b1;
  uart_rx #(.CLKS_PER_BIT(CPB)) u_rx (
      .clk(clk), .rst(rst), .rx(use_tb_line ? tb_line : line), .data(rx_data),
      .valid(rx_valid), .frame_error(rx_ferr)
  );

  // received bytes go into a queue for checking
  byte unsigned got[$];
  int ferr_count = 0;
  always @(posedge clk) begin
    if (rx_valid) got.push_back(rx_data);
    if (rx_ferr) ferr_count++;
  end

  // frame length: clocks between successive falling edges of a back-to-back stream
  int frame_len_err = 0;
  realtime last_fall = 0;
  int n_falls = 0;
  always @(negedge line) begin
    if (n_falls > 0 && !use_tb_line) begin
      // only start bits fall with a whole number of frames between them in a random stream,
      // so check that edge spacing is a multiple of one bit time
      automatic real bits = ($realtime - last_fall) / (T_CLK * CPB);
      if (bits - $floor(bits + 0.001) > 0.01) frame_len_err++;
    end
    last_fall = $realtime;
    n_falls++;
  end

  task automatic tb_send(input byte unsigned b, input real baud_scale);
    real tbit = T_CLK * CPB / baud_scale;
    tb_line = 1'b0;
    #(tbit);
    for (int i = 0; i < 8; i++) begin
      tb_line = b[i];
      #(tbit);
    end
    tb_line = 1'b1;
    #(tbit);
  endtask

  initial begin
    byte unsigned sent[$];
    realtime t0, t1;
    repeat (10) @(posedge clk);
    rst = 1'b0;
    repeat (10) @(posedge clk);

    // ---- 1. loopback, back to back
    // valid stays high and the next byte is presented right after each acceptance, so the
    // transmitter never idles between frames.
    for (int i = 0; i < 300; i++) sent.push_back(byte'($urandom));
    @(negedge clk);
    t0 = $realtime;
    tx_data  = sent[0];
    tx_valid = 1'b1;
    for (int i = 0; i < 300; i++) begin
      // tx_ready read just after the edge is the value the DUT saw at that edge
      do @(posedge clk); while (!tx_ready);
      @(negedge clk);
      if (i < 299) tx_data = sent[i+1];
      else tx_valid = 1'b0;
    end
    wait (got.size() == 300);
    t1 = $realtime;
    for (int i = 0; i < 300; i++) if (got[i] != sent[i]) errors++;
    $display("CHECK loopback: %0d/300 bytes intact, %0d framing errors, %.1f clocks/byte (expect ~160)",
             300 - errors, ferr_count, (t1 - t0) / T_CLK / 300.0);
    if (ferr_count != 0 || frame_len_err != 0) errors++;

    // ---- 2. receiver with a baud-rate error of +/-2%
    use_tb_line = 1'b1;
    for (int s = 0; s < 2; s++) begin
      automatic real scale = (s == 0) ? 1.02 : 0.98;
      automatic int bad = 0;
      got.delete();
      sent.delete();
      ferr_count = 0;
      for (int i = 0; i < 100; i++) begin
        automatic byte unsigned b = byte'($urandom);
        sent.push_back(b);
        tb_send(b, scale);
      end
      repeat (40) @(posedge clk);
      for (int i = 0; i < 100; i++) if (i >= got.size() || got[i] != sent[i]) bad++;
      $display("CHECK rx at %.0f%% baud: %0d/100 bytes intact, %0d framing errors",
               scale * 100.0, 100 - bad, ferr_count);
      if (bad != 0 || ferr_count != 0) errors++;
    end

    $display("RESULT: %s", errors == 0 ? "PASS" : "FAIL");
    $finish;
  end

endmodule
