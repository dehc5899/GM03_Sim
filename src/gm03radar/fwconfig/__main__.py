"""python -m gm03radar.fwconfig  ->  print every chirp sequence with firmware and derived values."""
from .loader import load_antenna_layout, load_chirp_sequences, load_modulation_groups


def main() -> None:
    cs = load_chirp_sequences()
    print(f"{'CS':6} {'Rx':>5} {'Tx':>5} {'fs MHz':>6} {'Nsmp':>5} {'Nchp':>5} {'Rbin':>5} {'Vbin':>5} "
          f"{'slope MHz/us':>12} {'B MHz':>7} {'dR m':>6} {'Rmax m':>7}  fc GHz")
    for c in cs.values():
        rx = "".join(str(i + 1) for i in c.rx_indices)
        tx = "".join(str(i + 1) for i in c.tx_indices)
        fcs = "/".join(f"{f / 1e9:.3f}" for f in c.valid_center_frequencies_hz)
        print(f"{c.name:6} {rx:>5} {tx:>5} {c.sample_rate_hz / 1e6:6.1f} {c.n_samples:5d} {c.n_chirps:5d} "
              f"{c.n_range_fft_out_bins:5d} {c.n_velocity_fft_v_bins:5d} {c.chirp_steepness_hz_per_us / 1e6:12.3f} "
              f"{c.sampled_bandwidth_hz / 1e6:7.1f} {c.range_resolution_m:6.3f} {c.max_output_range_m:7.1f}  {fcs}")
    print("\nModulation groups (cycle with diversity index 0):")
    for g in load_modulation_groups().values():
        print(f"  group {g.name}: {g.n_positions} positions, diversities {list(g.n_diversities[:g.n_positions])}, "
              f"cycle0 = {g.cycle(0)}")
    a = load_antenna_layout()
    lam = cs["1A"].wavelength_m
    print(f"\nAntennas (Tx {a.n_tx}, Rx {a.n_rx}); positions in units of lambda/2 at {lam * 1e3:.3f} mm:")
    print("  Tx y:", [round(x, 2) for x in a.tx_y_in_half_wavelengths(lam)])
    print("  Rx y:", [round(x, 2) for x in a.rx_y_in_half_wavelengths(lam)])


main()
