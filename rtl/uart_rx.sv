// uart_rx.sv - 8N1 serial receiver for the PC link.
//
// FPGA pin 15 is wired to the FT232H's ADBUS0, its TXD in serial (COM port) mode, so bytes the
// PC writes to the COM port arrive here. The line is asynchronous to clk, so it passes through
// two flip-flops first. Each bit is sampled in the middle of its bit time.
module uart_rx #(
    parameter int unsigned CLKS_PER_BIT = 16
) (
    input  logic       clk,
    input  logic       rst,
    input  logic       rx,           // serial line, idles high
    output logic [7:0] data,
    output logic       valid,        // one-clock pulse: data holds a new byte
    output logic       frame_error   // one-clock pulse: stop bit was low (byte dropped)
);

  localparam int unsigned CW = $clog2(CLKS_PER_BIT);

  logic [2:0] rx_sync;  // [0],[1] synchronizer, [2] previous value for edge detection
  logic       busy;
  logic [3:0] bit_index;  // 0 = start bit, 1..8 = data, 9 = stop
  logic [CW:0] clk_count;
  logic [7:0] shift;

  always_ff @(posedge clk) begin
    rx_sync     <= {rx_sync[1:0], rx};
    valid       <= 1'b0;
    frame_error <= 1'b0;
    if (rst) begin
      rx_sync   <= '1;
      busy      <= 1'b0;
      bit_index <= '0;
      clk_count <= '0;
    end else if (!busy) begin
      if (rx_sync[2] && !rx_sync[1]) begin  // falling edge: start bit
        busy      <= 1'b1;
        bit_index <= '0;
        // first sample half a bit later, in the middle of the start bit
        clk_count <= (CW + 1)'(CLKS_PER_BIT / 2 - 1);
      end
    end else if (clk_count == 0) begin
      clk_count <= (CW + 1)'(CLKS_PER_BIT - 1);
      bit_index <= bit_index + 1'b1;
      unique case (bit_index)
        4'd0: if (rx_sync[1]) busy <= 1'b0;  // start bit gone already: a glitch, ignore
        4'd9: begin
          busy <= 1'b0;
          if (rx_sync[1]) begin
            data  <= shift;
            valid <= 1'b1;
          end else begin
            frame_error <= 1'b1;
          end
        end
        default: shift <= {rx_sync[1], shift[7:1]};  // data bits arrive LSB first
      endcase
    end else begin
      clk_count <= clk_count - 1'b1;
    end
  end

endmodule
