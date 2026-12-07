// tb_reset_gen.sv - reset_gen holds rst while the PLL is unlocked and for 2^HOLD_BITS clocks
// after lock (plus 2 clocks of lock synchronizer), and reasserts it if lock drops.
`timescale 1ns / 1ps
module tb_reset_gen;

  localparam int unsigned HOLD_BITS = 8;  // short hold so the test is quick
  localparam int unsigned EXPECT = (1 << HOLD_BITS) + 2;

  logic clk = 1'b0;
  logic locked = 1'b0;
  logic rst;
  int   errors = 0;

  always #10.4167 clk = !clk;  // 48 MHz

  reset_gen #(.HOLD_BITS(HOLD_BITS)) dut (
      .clk   (clk),
      .locked(locked),
      .rst   (rst)
  );

  // Clocks from the edge where locked rises until rst falls. rst is sampled 1 ns after each
  // edge, once the flip-flops have updated.
  task automatic measure_release(output int cycles);
    cycles = 0;
    while (rst) begin
      @(posedge clk);
      #1;
      cycles++;
    end
  endtask

  initial begin
    int cycles;
    repeat (50) @(posedge clk);
    if (rst !== 1'b1) begin
      $error("rst not held while unlocked");
      errors++;
    end

    @(negedge clk) locked = 1'b1;
    measure_release(cycles);
    $display("CHECK release after lock: %0d clocks (expect %0d)", cycles, EXPECT);
    if (cycles != EXPECT) errors++;

    repeat (100) @(posedge clk);
    if (rst !== 1'b0) begin
      $error("rst reasserted without loss of lock");
      errors++;
    end

    // Loss of lock must reassert reset, then release again after a full hold time.
    @(negedge clk) locked = 1'b0;
    repeat (4) @(posedge clk);
    #1;
    $display("CHECK reset on lock loss: rst=%0b (expect 1)", rst);
    if (rst !== 1'b1) errors++;
    @(negedge clk) locked = 1'b1;
    measure_release(cycles);
    $display("CHECK release after relock: %0d clocks (expect %0d)", cycles, EXPECT);
    if (cycles != EXPECT) errors++;

    $display("RESULT: %s", errors == 0 ? "PASS" : "FAIL");
    $finish;
  end

endmodule
