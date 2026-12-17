// cordic_mag.sv - exact magnitude sqrt(I^2 + Q^2) by CORDIC in vectoring mode.
//
// The vector is first moved into the right half-plane (negate both if I < 0), then rotated
// towards the x axis ITER times: each step adds or subtracts shifted copies so y goes to 0 and
// x grows to K * |v|, with K = 1.6468 (the AGC absorbs K). Each step takes three clocks: the
// shifted copies (a wide mux), the rotation direction (negate or not), then a plain add, which
// keeps every path short at 48 MHz. 16 steps take 50 of the 2048 clocks between samples.
//
// Why not the cheaper alpha-max-plus-beta-min estimate: the clock's ppm error leaves the
// carrier some Hz off 0 Hz, so the I/Q vector rotates, and the estimate's angle-dependent
// error would become an audible buzz.
module cordic_mag #(
    parameter int unsigned W_IN = 16,
    parameter int unsigned ITER = 16
) (
    input  logic                   clk,
    input  logic                   rst,
    input  logic signed [W_IN-1:0] i_in,
    input  logic signed [W_IN-1:0] q_in,
    input  logic                   start,     // one-clock pulse: i_in and q_in are valid
    output logic        [W_IN-1:0] mag,       // K * |v| / 2, unsigned, saturated
    output logic                   mag_valid  // one-clock pulse
);

  localparam int unsigned W  = W_IN + 4;  // headroom for K * sqrt(2) growth and the sign
  localparam int unsigned IW = $clog2(ITER);

  logic signed [W-1:0] x, y, xs, ys, dx, dy;
  logic [IW-1:0] step;
  logic [1:0] phase;  // 0: shifted copies, 1: apply the rotation direction, 2: add
  logic busy, finish, y_neg, load;
  logic signed [W-1:0] x0, y0;  // the input moved into the right half-plane

  // Control (with reset)
  always_ff @(posedge clk) begin
    mag_valid <= 1'b0;
    finish    <= 1'b0;
    if (rst) begin
      busy  <= 1'b0;
      phase <= '0;
      step  <= '0;
      mag   <= '0;
    end else if (load) begin
      step  <= '0;
      phase <= '0;
      busy  <= 1'b1;
    end else if (busy) begin
      phase <= (phase == 2'd2) ? 2'd0 : phase + 1'b1;
      if (phase == 2'd2) begin
        step <= step + 1'b1;
        if (step == IW'(ITER - 1)) begin
          busy   <= 1'b0;
          finish <= 1'b1;
        end
      end
    end else if (finish) begin
      // x / 2, saturated to W_IN unsigned bits
      mag       <= (x[W-1:W_IN+1] != 0) ? '1 : x[W_IN:1];
      mag_valid <= 1'b1;
    end
  end

  // Datapath (no reset: keeping rst out of the adder input muxes keeps the paths short).
  // One step: y >= 0 -> x += y >> i, y -= x >> i;  y < 0 -> x -= y >> i, y += x >> i.
  always_ff @(posedge clk) begin
    load <= start && !rst;
    // into the right half-plane: (I, Q) -> (-I, -Q) is a 180 degree turn, magnitude kept.
    // Computed in its own clock (start), then copied into x/y (load).
    if (start) begin
      x0 <= (i_in < 0) ? -W'(i_in) : W'(i_in);
      y0 <= (i_in < 0) ? -W'(q_in) : W'(q_in);
    end
    if (load) begin
      x <= x0;
      y <= y0;
    end else if (busy) begin
      unique case (phase)
        2'd0: begin
          xs    <= x >>> step;
          ys    <= y >>> step;
          y_neg <= y[W-1];
        end
        2'd1: begin
          dx <= y_neg ? -ys : ys;
          dy <= y_neg ? xs : -xs;
        end
        default: begin
          x <= x + dx;
          y <= y + dy;
        end
      endcase
    end
  end

endmodule
