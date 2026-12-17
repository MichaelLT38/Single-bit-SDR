// top.sv - UPduino 3.0 one-bit AM radio, board-level top.
//
// One 48 MHz clock domain from the PLL. MILESTONE selects how much of the design is built
// (the build prompt's section 11), so each hardware checkpoint uses this same file:
//   0  PLL + heartbeat: the green LED blinks at exactly 1 Hz. The PC link echoes every byte
//      back (scripts/link_test.py checks it) and flashes the blue LED on traffic.
//   2-4  the receiver (radio_core): audio streams to the PC app (scripts/radio.py), which also
//      tunes it. LED: green brightness = carrier level, red = front-end bias wrong (bit density
//      outside 25..75 %) or audio clipping, blue = test transmitter on.
//
// PC link: the UPduino's FT232H USB chip is wired to the FPGA's configuration-flash pins. After
// configuration the FPGA may use them, and when the PC opens the board's COM port the FT232H
// runs as a 3 Mbaud serial port: its TXD (ADBUS0) reaches pin 15 (pc_rx) and its RXD (ADBUS1,
// through R12) listens to pin 14 (pc_tx). Pins 16 (flash CS#, held high by R8) and 17 are left
// alone so the flash stays deselected.
//
// RGB LED: the UPduino's LED sits on the RGB driver pins 39/40/41 (RGB0/RGB1/RGB2). On this
// board the colours were observed as RGB0 = red, RGB1 = green, RGB2 = blue; the M0 build checks
// that again (the blink must be green).
module top #(
    parameter int DEFAULT_KHZ = 1290,   // power-on station (WHIO Dayton)
    parameter     FRONTEND    = "EXT",  // "EXT": TLV3501 comparator (Path A); "DIFF": Path B
    parameter int USE_FIR     = 0,      // 1: FIR channel filter before the detector (M5)
    parameter int FB_INVERT   = 0,      // 1: comparator inputs wired the other way round
    parameter int MILESTONE   = 0,
    // 1: run from the chip's internal 48 MHz oscillator instead of the PLL. Bench tests only:
    // it is accurate to only +/-10 %, far too poor for tuning a station, but it needs no 12 MHz
    // clock (jumper R16). Not usable with MILESTONE 99, which has its own HSOSC.
    parameter int USE_HSOSC   = 0
) (
    input  logic clk_12m,    // gpio_20, board oscillator (R16 shorted)
    input  logic comp_in,    // gpio_21, comparator output
    output logic fb_out,     // gpio_19, threshold feedback to the comparator's -IN
    output logic audio_out,  // gpio_18, sigma-delta audio
    output logic test_tx,    // gpio_13, self-test AM carrier
    input  logic btn_up,     // gpio_23, to GND when pressed (pull-up)
    input  logic btn_down,   // gpio_25, to GND when pressed (pull-up)
    input  logic test_en_n,  // gpio_26, jumper to GND enables test_tx (pull-up)
    output logic pc_tx,      // pin 14, serial to the PC (FT232H RXD), on-board trace
    input  logic pc_rx,      // pin 15, serial from the PC (FT232H TXD), on-board trace
    output tri   pc_aux,     // pin 17, FT232H ADBUS2: driven only by the MILESTONE 99 diagnostic
    output logic led_r,      // pin 39, RGB0
    output logic led_g,      // pin 40, RGB1
    output logic led_b       // pin 41, RGB2
);

  import am_radio_pkg::*;

  // ---------------------------------------------------------------- clock and reset
  logic clk, locked, rst;

  generate
    if (USE_HSOSC != 0) begin : g_hsosc_clk
      HSOSC #(.CLKHF_DIV("0b00")) u_hsosc (  // 48 MHz nominal, undivided
          .CLKHFPU(1'b1),
          .CLKHFEN(1'b1),
          .CLKHF  (clk)
      );
      assign locked = 1'b1;  // reset_gen still waits 2^16 clocks after configuration
    end else begin : g_pll_clk
      pll_48m u_pll (
          .clk_ref(clk_12m),
          .clk    (clk),
          .locked (locked)
      );
    end
  endgenerate

  reset_gen u_reset (
      .clk   (clk),
      .locked(locked),
      .rst   (rst)
  );

  // ---------------------------------------------------------------- RGB LED driver
  // The LED pins are open-drain current sinks driven by the RGB hard IP; a PWM input high turns
  // its LED on. Half-current mode with the lowest setting gives 2 mA, plenty for an indicator.
  logic pwm_r, pwm_g, pwm_b;

  RGB #(
      .CURRENT_MODE("1"),         // 1 = half current
      .RGB0_CURRENT("0b000001"),  // 4 mA full scale, 2 mA in half-current mode
      .RGB1_CURRENT("0b000001"),
      .RGB2_CURRENT("0b000001")
  ) u_rgb (
      .CURREN  (1'b1),
      .RGBLEDEN(1'b1),
      .RGB0PWM (pwm_r),
      .RGB1PWM (pwm_g),
      .RGB2PWM (pwm_b),
      .RGB0    (led_r),
      .RGB1    (led_g),
      .RGB2    (led_b)
  );

  // ---------------------------------------------------------------- PC link (3 Mbaud serial)
  logic [7:0] link_rx_data, link_tx_data;
  logic link_rx_valid, link_rx_ferr, link_tx_valid, link_tx_ready;
  logic link_tx_line, pc_tx_diag, pc_aux_diag;

  uart_rx #(.CLKS_PER_BIT(16)) u_link_rx (
      .clk        (clk),
      .rst        (rst),
      .rx         (pc_rx),
      .data       (link_rx_data),
      .valid      (link_rx_valid),
      .frame_error(link_rx_ferr)
  );

  uart_tx #(.CLKS_PER_BIT(16)) u_link_tx (
      .clk  (clk),
      .rst  (rst),
      .data (link_tx_data),
      .valid(link_tx_valid),
      .ready(link_tx_ready),
      .tx   (link_tx_line)
  );

  // pc_tx is the UART output, except in the pin diagnostic build (MILESTONE 99)
  assign pc_tx = (MILESTONE == 99) ? pc_tx_diag : link_tx_line;
  // Pin 17 is the flash data-out line and, when the PC has the COM port open, the FT232H's RTS#
  // output. Normal builds leave it undriven (high impedance).
  assign pc_aux = (MILESTONE == 99) ? pc_aux_diag : 1'bz;

  // Blue LED: a 50 ms flash whenever a byte arrives from the PC.
  // Timing note for every long timer in this design: count DOWN past zero and use the sign bit
  // as the "finished" flag. A "count != 0" or "count == N" test across 20+ bits is a long chain
  // of logic on the iCE40 and does not meet 48 MHz; the sign bit is a single wire.
  logic [22:0] link_flash;  // bit 22 set = finished (flash off)
  logic link_flash_on;
  always_ff @(posedge clk) begin
    if (rst) link_flash <= '1;
    else if (link_rx_valid) link_flash <= 23'd2_400_000;
    else if (!link_flash[22]) link_flash <= link_flash - 1'b1;
  end
  assign link_flash_on = !link_flash[22];

  // ---------------------------------------------------------------- milestone builds
  generate
    if (MILESTONE == 0) begin : g_m0
      // Link check: echo each received byte. The PC's baud clock and ours differ by a few ppm,
      // so a byte can arrive a clock before the transmitter is free; hold it until then.
      logic [7:0] echo_byte;
      logic echo_pending;
      always_ff @(posedge clk) begin
        if (rst) begin
          echo_pending <= 1'b0;
        end else begin
          if (link_tx_valid && link_tx_ready) echo_pending <= 1'b0;
          if (link_rx_valid) begin
            echo_byte    <= link_rx_data;
            echo_pending <= 1'b1;
          end
        end
      end
      assign link_tx_data  = echo_byte;
      assign link_tx_valid = echo_pending;

      // Heartbeat: toggle every 24,000,000 clocks, a 1 Hz blink if the PLL really makes
      // 48 MHz. A wrong rate means the PLL or the 12 MHz clock (jumper R16) is wrong; no blink
      // at all means the PLL never locked.
      // The counter runs HALF_PERIOD-2 down to -1: HALF_PERIOD clocks per toggle, and the sign
      // bit marks the end (see the timing note above).
      localparam int unsigned HALF_PERIOD = F_CLK_HZ / 2;
      localparam int unsigned HBW = $clog2(HALF_PERIOD);
      logic [HBW:0] hb_count;  // top bit = sign
      logic hb;

      always_ff @(posedge clk) begin
        if (rst) begin
          hb_count <= (HBW + 1)'(HALF_PERIOD - 2);
          hb       <= 1'b0;
        end else if (hb_count[HBW]) begin
          hb_count <= (HBW + 1)'(HALF_PERIOD - 2);
          hb       <= !hb;
        end else begin
          hb_count <= hb_count - 1'b1;
        end
      end

      assign pwm_g     = hb;
      assign pwm_r     = link_rx_ferr;  // invisible unless framing errors are frequent
      assign pwm_b     = link_flash_on;
      assign fb_out    = 1'b0;
      assign audio_out = 1'b0;
      assign test_tx   = 1'b0;
      assign pc_tx_diag = 1'b1;
      assign pc_aux_diag = 1'b0;
    end else if (MILESTONE == 99) begin : g_pin_diag
      // Clock and PC-link pin diagnostic (scripts/pin_diag.py). Three free-running counters,
      // each toggling its output about 3 times a second, on three different clocks:
      //   pin 14 (ADBUS1) = internal 48 MHz oscillator counter while pin 15 (ADBUS0) is high,
      //                     12 MHz board-oscillator counter while pin 15 is held low
      //   pin 17 (ADBUS2) = PLL (48 MHz system clock) counter
      // The internal oscillator needs nothing external, so it separates "pin not connected"
      // from "clock not running" (jumper R16 open means no 12 MHz and no PLL clock).
      logic clk_hs;
      HSOSC #(.CLKHF_DIV("0b00")) u_hsosc (  // 48 MHz, undivided
          .CLKHFPU(1'b1),
          .CLKHFEN(1'b1),
          .CLKHF  (clk_hs)
      );
      logic [23:0] hs_count, pll_count;
      logic [21:0] osc12_count;
      always_ff @(posedge clk_hs) hs_count <= hs_count + 1'b1;          // bit 23: 2.9 Hz
      always_ff @(posedge clk_12m) osc12_count <= osc12_count + 1'b1;   // bit 21: 2.9 Hz
      always_ff @(posedge clk) pll_count <= pll_count + 1'b1;           // bit 23: 2.9 Hz
      assign pc_tx_diag = pc_rx ? hs_count[23] : osc12_count[21];
      assign pc_aux_diag = pll_count[23];
      assign pwm_g      = pll_count[23];
      assign pwm_r      = 1'b0;
      assign pwm_b      = hs_count[23];
      assign fb_out     = 1'b0;
      assign audio_out  = 1'b0;
      assign test_tx    = 1'b0;
      assign link_tx_data  = '0;
      assign link_tx_valid = 1'b0;
    end else begin : g_radio
      // The receiver. The PC app sends the tuning word; until then DEFAULT_KHZ applies.
      localparam logic [31:0] DEFAULT_TW = TW_530K + 32'(khz_to_chan(DEFAULT_KHZ)) * STEP_10K;
      logic [15:0] carrier;
      logic [7:0] density;
      logic clip, test_on, audio_valid;
      logic signed [15:0] audio;
      logic [31:0] tw;

      // Clock meter: board clocks counted while the PC's serial line is low. The PC times its
      // 0x00 bytes with the FT232H crystal, so this measures our clock (see pc_link.sv).
      logic [1:0] meter_rx;
      logic [23:0] meter;
      always_ff @(posedge clk) begin
        meter_rx <= {meter_rx[0], pc_rx};
        if (!meter_rx[1]) meter <= meter + 1'b1;
      end

      radio_core #(.DEFAULT_TW(DEFAULT_TW), .FB_INVERT(FB_INVERT)) u_radio (
          .clk(clk), .rst(rst), .comp_pin(comp_in), .fb_pin(fb_out), .test_pin(test_tx),
          .audio_pin(audio_out), .test_en(!test_en_n), .meter(meter),
          .link_rx_data(link_rx_data), .link_rx_valid(link_rx_valid),
          .link_tx_data(link_tx_data), .link_tx_valid(link_tx_valid),
          .link_tx_ready(link_tx_ready),
          .carrier(carrier), .density(density), .clip(clip), .test_on(test_on),
          .audio(audio), .audio_valid(audio_valid), .tw(tw)
      );

      // LED. Green: brightness follows log2(carrier level), as an 8-bit PWM duty of 16 per bit.
      // Red: bit density outside 25..75 % (bias or feedback wiring wrong) or recent clipping.
      // Blue: test transmitter on.
      logic [7:0] pwm_count;
      logic [3:0] level;
      logic [22:0] clip_hold;  // ~0.17 s hold so a clip is visible; sign bit = expired
      always_ff @(posedge clk) begin
        pwm_count <= pwm_count + 1'b1;
        level     <= 4'd0;
        for (int k = 0; k < 16; k++) if (carrier[k]) level <= 4'(k);
        if (rst) clip_hold <= '1;
        else if (clip) clip_hold <= 23'd8_000_000;
        else if (!clip_hold[22]) clip_hold <= clip_hold - 1'b1;
      end
      assign pwm_g = (pwm_count < {level, 4'b0});
      assign pwm_r = (density < 8'd64) || (density > 8'd192) || !clip_hold[22];
      assign pwm_b = test_on;
      assign pc_tx_diag = 1'b1;
      assign pc_aux_diag = 1'b0;
    end
  endgenerate

endmodule
