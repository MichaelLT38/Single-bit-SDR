// uart_tx.sv - 8N1 serial transmitter for the PC link.
//
// The UPduino's FT232H is wired to FPGA pin 14 on its ADBUS1 line, which is the chip's RXD in
// its serial (COM port) mode. So bytes sent here arrive on the PC's COM port. At 48 MHz,
// CLKS_PER_BIT = 16 gives 3,000,000 baud exactly, a rate the FT232H also makes exactly.
module uart_tx #(
    parameter int unsigned CLKS_PER_BIT = 16
) (
    input  logic       clk,
    input  logic       rst,
    input  logic [7:0] data,
    input  logic       valid,  // send data; accepted when ready is high
    output logic       ready,  // idle, a new byte may be given
    output logic       tx      // serial line, idles high
);

  localparam int unsigned CW = $clog2(CLKS_PER_BIT);

  logic [8:0] shift;      // {data, start bit}, shifted out LSB first
  logic [3:0] bits_left;  // start + 8 data + stop = 10 bit times
  logic [CW-1:0] clk_count;
  logic last_tick;        // last clock of the current bit time

  assign last_tick = (clk_count == CW'(CLKS_PER_BIT - 1));
  // Ready when idle, and also on the last clock of the stop bit, so back-to-back bytes take
  // exactly 10 bit times each.
  assign ready = (bits_left == 0) || (bits_left == 1 && last_tick);

  always_ff @(posedge clk) begin
    if (rst) begin
      tx        <= 1'b1;
      bits_left <= '0;
      clk_count <= '0;
      shift     <= '1;
    end else if (ready && valid) begin
      shift     <= {data, 1'b0};
      bits_left <= 4'd10;
      clk_count <= '0;
      tx        <= 1'b0;  // start bit begins now
    end else if (bits_left != 0) begin
      if (last_tick) begin
        clk_count <= '0;
        bits_left <= bits_left - 1'b1;
        // next bit: the data bits LSB first, then the stop bit (1), then idle (1)
        shift     <= {1'b1, shift[8:1]};
        tx        <= (bits_left == 1) ? 1'b1 : shift[1];
      end else begin
        clk_count <= clk_count + 1'b1;
      end
    end
  end

endmodule
