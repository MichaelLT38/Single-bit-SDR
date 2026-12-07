// am_radio_pkg.sv - constants shared by the AM radio RTL and testbenches.
//
// Everything runs from one 48 MHz clock. The NCO's output frequency is
//   f = tw * F_CLK_HZ / 2^32,  so  tw = round(f * 2^32 / F_CLK_HZ).
// scripts/tuning.py prints and checks these numbers.
package am_radio_pkg;

  localparam int unsigned F_CLK_HZ = 48_000_000;

  // ---- AM broadcast band, US 10 kHz channel raster ----
  localparam int unsigned BAND_LO_KHZ = 530;
  localparam int unsigned BAND_HI_KHZ = 1700;
  localparam int unsigned CHAN_STEP_KHZ = 10;
  localparam int unsigned N_CHANNELS = (BAND_HI_KHZ - BAND_LO_KHZ) / CHAN_STEP_KHZ + 1;  // 118
  localparam int unsigned CHAN_W = $clog2(N_CHANNELS);                                   // 7

  // Tuning word for 530 kHz and for one 10 kHz step. tw = TW_530K + n * STEP_10K has at most
  // 0.19 Hz error across the band, which an envelope detector cannot hear.
  localparam logic [31:0] TW_530K  = 32'd47_423_597;
  localparam logic [31:0] STEP_10K = 32'd894_785;

  // Channel index for a frequency in kHz (530 -> 0, 1290 -> 76, 1700 -> 117).
  function automatic logic [CHAN_W-1:0] khz_to_chan(input int unsigned khz);
    return CHAN_W'((khz - BAND_LO_KHZ) / CHAN_STEP_KHZ);
  endfunction

  // ---- Decimation: CIC, N = 3 stages, R = 2048, so baseband runs at 23,437.5 Hz ----
  localparam int unsigned CIC_R = 2048;
  localparam int unsigned CIC_N = 3;

endpackage
