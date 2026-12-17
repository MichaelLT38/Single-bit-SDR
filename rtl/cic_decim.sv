// cic_decim.sv - CIC decimator: N = 3 stages, decimation R = 2048, differential delay M = 1.
//
// Three integrators run at the full 48 MHz; every R clocks the integrator output is taken and
// three combs (y[n] = x[n] - x[n-1]) run once. The result is a low-pass filter with DC gain
// R^N = 2^33 and an output rate of 48 MHz / 2048 = 23,437.5 Hz.
//
// Register width: input bits + N*log2(R) = 8 + 33 = 41. The integrators overflow and wrap in
// two's complement; that is intentional and harmless, because the combs subtract with the same
// wraparound and the true output always fits in 41 bits.
//
// The combs are registered stage by stage on the same strobe, so each adds one output sample of
// latency (a pure delay; the frequency response is unchanged).
// Split-carry integrators: a 41-bit add per clock is too slow at 48 MHz on the iCE40, so each
// integrator is a low half (SPLIT bits) and a high half whose carry-in is the low half's
// registered carry. Every high half (and the high part of the input) runs exactly one clock
// behind the low halves, which keeps the cascade consistent; the comb tap re-aligns them.
// Pruning: only the top W_OUT bits reach the output, so the combs drop the integrator output's
// lowest PRUNE bits and keep 9 guard bits below the output. The added error is about 1/400 of
// an output LSB, and 25-bit combs meet 48 MHz where 41-bit ones do not.
// The 16-bit output is the top of the 41-bit result, rounded: full-scale input (+/-127) gives
// +/-32512.
module cic_decim #(
    parameter int unsigned W_IN  = 8,
    parameter int unsigned LOG2R = 11,
    parameter int unsigned N     = 3,
    parameter int unsigned W_OUT = 16,
    parameter int unsigned GUARD = 9,   // comb bits kept below the output (>= 1)
    parameter int unsigned SPLIT = 21   // low-half width of the split-carry integrators
) (
    input  logic                    clk,
    input  logic                    rst,
    input  logic signed [W_IN-1:0]  x,
    output logic signed [W_OUT-1:0] y,
    output logic                    y_valid,  // one-clock pulse per output sample
    output logic signed [W_IN+N*LOG2R-1:0] y_full  // unscaled result (for tests)
);

  localparam int unsigned W     = W_IN + N * LOG2R;  // 41: integrator width
  localparam int unsigned WC    = W_OUT + GUARD;     // 25: comb width after pruning
  localparam int unsigned PRUNE = W - WC;            // 16 low bits dropped before the combs

  localparam int unsigned WH    = W - SPLIT;        // high-half width

  logic [SPLIT-1:0] lo [N];  // integrator low halves (current)
  logic [WH-1:0]    hi [N];  // integrator high halves (one clock behind)
  logic             cy [N];  // registered carries from low to high half
  logic [WH-1:0]    x_hi_d;  // high part of the input, delayed to match
  logic [SPLIT-1:0] lo_tap;  // last low half, delayed to match its high half
  logic signed [W-1:0] x_ext;
  logic signed [W-1:0] tap;   // last integrator output (one clock late)
  logic signed [WC-1:0] comb_in [N];   // previous input of each comb
  logic signed [WC-1:0] comb_out [N];
  logic [LOG2R-1:0] count;
  logic strobe, strobe_d;

  always_ff @(posedge clk) begin
    if (rst) begin
      for (int k = 0; k < N; k++) begin
        lo[k]       <= '0;
        hi[k]       <= '0;
        cy[k]       <= 1'b0;
        comb_in[k]  <= '0;
        comb_out[k] <= '0;
      end
      x_hi_d   <= '0;
      lo_tap   <= '0;
      count    <= '0;
      strobe   <= 1'b0;
      strobe_d <= 1'b0;
      y        <= '0;
      y_valid  <= 1'b0;
    end else begin
      // integrators (wrapping), split carry
      {cy[0], lo[0]} <= {1'b0, lo[0]} + {1'b0, x_ext[SPLIT-1:0]};
      hi[0]          <= hi[0] + x_hi_d + WH'(cy[0]);
      x_hi_d         <= x_ext[W-1:SPLIT];
      for (int k = 1; k < N; k++) begin
        {cy[k], lo[k]} <= {1'b0, lo[k]} + {1'b0, lo[k-1]};
        hi[k]          <= hi[k] + hi[k-1] + WH'(cy[k]);
      end
      lo_tap <= lo[N-1];

      // decimation: every 2^LOG2R clocks
      count  <= count + 1'b1;
      strobe <= (count == '1);

      if (strobe) begin
        comb_in[0]  <= tap[W-1:PRUNE];
        comb_out[0] <= tap[W-1:PRUNE] - comb_in[0];
        for (int k = 1; k < N; k++) begin
          comb_in[k]  <= comb_out[k-1];
          comb_out[k] <= comb_out[k-1] - comb_in[k];
        end
      end

      // output one clock after the combs update: round to nearest, then take the top bits
      strobe_d <= strobe;
      y_valid  <= strobe_d;
      if (strobe_d) y <= W_OUT'((comb_out[N-1] + (WC'(1) <<< (WC - W_OUT - 1))) >>> (WC - W_OUT));
    end
  end

  assign x_ext  = W'(x);
  assign tap    = {hi[N-1], lo_tap};
  assign y_full = {comb_out[N-1], PRUNE'(0)};  // the result at full scale (low bits pruned)

endmodule
