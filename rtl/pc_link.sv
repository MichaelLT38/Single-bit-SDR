// pc_link.sv - frames the audio for the PC, and decodes commands from it.
//
// To the PC: one frame per 64 audio samples (about 366 frames/s), 137 bytes:
//   0xA5 0x5A  counter  carrier_hi carrier_lo  density  status  meter  (8-byte header)
//   64 x audio sample, signed 16-bit, high byte first                  (128 bytes)
//   checksum: XOR of the 136 bytes before it
//   status bit 7 = audio clipped during the previous frame, bit 6 = test transmitter on.
//   meter: the clock meter (top.sv: board clocks counted while the PC's serial line is low),
//   24 bits sent one byte per frame: counter % 4 = 0, 1, 2 carry bits 23-16, 15-8, 7-0 of a
//   snapshot taken at the start of the counter % 4 = 0 frame; counter % 4 = 3 carries 0xC5.
//   The PC sends N bytes of 0x00 (each holds the line low for exactly 9 bit times, timed by
//   the FT232H's crystal) and computes the board clock = delta * 3 MHz / (9 N).
// Bytes go out as each sample arrives, so no buffer is needed: the header and one sample take
// 10 bytes = 1600 clocks at 3 Mbaud, inside the 2048 clocks between samples.
//
// From the PC:
//   'T' (0x54) + 4 bytes  set the NCO tuning word (high byte first). The PC computes it from the
//                         board clock it measures, so tuning stays right even on the internal
//                         oscillator.
//   'E' (0x45) + 1 byte   test transmitter off (0) or on (1)
//   'F' (0x46) + 1 byte   feedback mode (frontend.sv): 0 normal, 1 inverted, 2 low, 3 high
//   'B' (0x42) + 1 byte   test-pin idle level (test_tx.sv): 0..4 = 0/25/50/75/100 % high, which
//                         shifts the comparator's +IN bias through R5
module pc_link (
    input  logic               clk,
    input  logic               rst,
    // frame contents
    input  logic signed [15:0] audio,
    input  logic               audio_valid,
    input  logic        [15:0] carrier,
    input  logic        [7:0]  density,
    input  logic               clip,
    input  logic               test_on,
    input  logic        [23:0] meter,
    // commands
    output logic        [31:0] tw_cmd,
    output logic               tw_cmd_valid,
    output logic               test_cmd,
    output logic               test_cmd_valid,
    output logic        [1:0]  fb_cmd,
    output logic               fb_cmd_valid,
    output logic        [2:0]  bias_cmd,
    output logic               bias_cmd_valid,
    // UART byte interface
    input  logic        [7:0]  rx_data,
    input  logic               rx_valid,
    output logic        [7:0]  tx_data,
    output logic               tx_valid,
    input  logic               tx_ready
);

  // ---------------- transmit
  logic [5:0]  sidx;           // sample index in the frame
  logic [3:0]  pos, endpos;    // byte position: 0-7 header, 8-9 sample, 10 checksum
  logic [7:0]  fcount, csum;
  logic [15:0] s_audio, h_carrier;
  logic [7:0]  h_density, h_status;
  logic        clip_seen;
  logic [23:0] meter_snap;
  logic [7:0]  meter_byte;
  always_comb begin
    unique case (fcount[1:0])
      2'd0:    meter_byte = meter_snap[23:16];
      2'd1:    meter_byte = meter_snap[15:8];
      2'd2:    meter_byte = meter_snap[7:0];
      default: meter_byte = 8'hC5;
    endcase
  end

  always_comb begin
    unique case (pos)
      4'd0:    tx_data = 8'hA5;
      4'd1:    tx_data = 8'h5A;
      4'd2:    tx_data = fcount;
      4'd3:    tx_data = h_carrier[15:8];
      4'd4:    tx_data = h_carrier[7:0];
      4'd5:    tx_data = h_density;
      4'd6:    tx_data = h_status;
      4'd7:    tx_data = meter_byte;
      4'd8:    tx_data = s_audio[15:8];
      4'd9:    tx_data = s_audio[7:0];
      4'd10:   tx_data = csum;
      default: tx_data = 8'h00;
    endcase
  end
  assign tx_valid = (pos != endpos);

  always_ff @(posedge clk) begin
    if (rst) begin
      sidx      <= '0;
      pos       <= '0;
      endpos    <= '0;
      fcount    <= '0;
      csum      <= '0;
      clip_seen <= 1'b0;
    end else begin
      if (clip) clip_seen <= 1'b1;
      if (audio_valid) begin
        s_audio <= audio;
        sidx    <= sidx + 1'b1;
        endpos  <= (sidx == 6'd63) ? 4'd11 : 4'd10;
        if (sidx == 0) begin
          pos       <= 4'd0;
          h_carrier <= carrier;
          h_density <= density;
          h_status  <= {clip_seen || clip, test_on, 6'd0};
          clip_seen <= 1'b0;
          if (fcount[1:0] == 2'd0) meter_snap <= meter;
        end else begin
          pos <= 4'd8;
        end
      end else if (tx_valid && tx_ready) begin
        if (pos == 4'd10) fcount <= fcount + 1'b1;  // frame finished
        csum <= (pos == 4'd0) ? tx_data : (pos == 4'd10) ? csum : csum ^ tx_data;
        pos  <= pos + 1'b1;
      end
    end
  end

  // ---------------- receive commands
  typedef enum logic [2:0] {IDLE, TW_BYTES, TEST_BYTE, FB_BYTE, BIAS_BYTE} rx_state_t;
  rx_state_t state;
  logic [1:0] nbytes;
  logic [31:0] tw_shift;

  always_ff @(posedge clk) begin
    tw_cmd_valid   <= 1'b0;
    test_cmd_valid <= 1'b0;
    fb_cmd_valid   <= 1'b0;
    bias_cmd_valid <= 1'b0;
    if (rst) begin
      state <= IDLE;
    end else if (rx_valid) begin
      unique case (state)
        IDLE: begin
          if (rx_data == 8'h54) begin
            state  <= TW_BYTES;
            nbytes <= '0;
          end else if (rx_data == 8'h45) begin
            state <= TEST_BYTE;
          end else if (rx_data == 8'h46) begin
            state <= FB_BYTE;
          end else if (rx_data == 8'h42) begin
            state <= BIAS_BYTE;
          end
        end
        TW_BYTES: begin
          tw_shift <= {tw_shift[23:0], rx_data};
          nbytes   <= nbytes + 1'b1;
          if (nbytes == 2'd3) begin
            tw_cmd       <= {tw_shift[23:0], rx_data};
            tw_cmd_valid <= 1'b1;
            state        <= IDLE;
          end
        end
        TEST_BYTE: begin
          test_cmd       <= rx_data[0];
          test_cmd_valid <= 1'b1;
          state          <= IDLE;
        end
        FB_BYTE: begin
          fb_cmd       <= rx_data[1:0];
          fb_cmd_valid <= 1'b1;
          state        <= IDLE;
        end
        BIAS_BYTE: begin
          bias_cmd       <= (rx_data > 8'd4) ? 3'd4 : rx_data[2:0];
          bias_cmd_valid <= 1'b1;
          state          <= IDLE;
        end
        default: state <= IDLE;
      endcase
    end
  end

endmodule
