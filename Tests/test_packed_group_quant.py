"""Isolated codec tests extracted from the original real-LLM test suite."""
import unittest

import numpy as np

from RealLLM.codecs import (
    MAX_DECODED_MATRIX_ELEMENTS,
    PackedGroupQuantBackend,
    PackedGroupQuantRepresentation,
    sha256_bytes,
)


class PackedGroupQuantTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(20260729)
        self.matrix = rng.normal(0.0, 0.5, size=(17, 32)).astype(np.float32)

    def test_all_registered_bit_widths_round_trip_through_container(self):
        previous_error = float("inf")
        for bits in (4, 5, 6, 7, 8):
            with self.subTest(bits=bits):
                encoded = PackedGroupQuantBackend.encode(
                    self.matrix, bits=bits, group_size=16
                )
                parsed = PackedGroupQuantRepresentation.from_bytes(
                    encoded.to_bytes()
                )
                self.assertEqual(parsed.metadata, encoded.metadata)
                self.assertEqual(parsed.payload, encoded.payload)
                self.assertTrue(
                    np.array_equal(
                        parsed.reconstructed, encoded.reconstructed
                    )
                )
                error = float(
                    np.sqrt(
                        np.mean(
                            (
                                parsed.reconstructed.astype(np.float64)
                                - self.matrix.astype(np.float64)
                            )
                            ** 2
                        )
                    )
                )
                self.assertLess(error, previous_error)
                previous_error = error

    def test_container_is_byte_identical_and_counts_every_byte(self):
        first = PackedGroupQuantBackend.encode(
            self.matrix, bits=7, group_size=32
        )
        second = PackedGroupQuantBackend.encode(
            self.matrix.copy(), bits=7, group_size=32
        )
        self.assertEqual(first.to_bytes(), second.to_bytes())
        expected_scale_bytes = self.matrix.shape[0] * 2
        expected_packed_bytes = (
            self.matrix.size * 7 + 7
        ) // 8
        self.assertEqual(first.metadata["scaleBytes"], expected_scale_bytes)
        self.assertEqual(first.metadata["packedBytes"], expected_packed_bytes)
        self.assertEqual(
            first.payload_bytes, expected_scale_bytes + expected_packed_bytes
        )
        self.assertEqual(first.container_bytes, len(first.to_bytes()))

    def test_zero_matrix_is_exact(self):
        zero = np.zeros((5, 32), dtype=np.float32)
        encoded = PackedGroupQuantBackend.encode(
            zero, bits=7, group_size=16
        )
        self.assertTrue(np.array_equal(encoded.reconstructed, zero))

    def test_zlib_scale_storage_is_lossless_and_counted(self):
        tiled = np.tile(self.matrix, (16, 1))
        raw = PackedGroupQuantBackend.encode(
            tiled, bits=7, group_size=16, scale_compression="none"
        )
        compressed = PackedGroupQuantBackend.encode(
            tiled, bits=7, group_size=16, scale_compression="zlib-9"
        )
        self.assertTrue(
            np.array_equal(raw.reconstructed, compressed.reconstructed)
        )
        self.assertLess(
            compressed.metadata["storedScaleBytes"],
            compressed.metadata["scaleBytes"],
        )
        self.assertLess(compressed.container_bytes, raw.container_bytes)
        parsed = PackedGroupQuantBackend.from_bytes(compressed.to_bytes())
        self.assertTrue(
            np.array_equal(parsed.reconstructed, compressed.reconstructed)
        )

    def test_invalid_inputs_and_corruption_are_rejected(self):
        with self.assertRaises(ValueError):
            PackedGroupQuantBackend.encode(
                self.matrix.astype(np.float64), bits=7, group_size=16
            )
        with self.assertRaises(ValueError):
            PackedGroupQuantBackend.encode(
                self.matrix, bits=9, group_size=16
            )
        with self.assertRaises(ValueError):
            PackedGroupQuantBackend.encode(
                self.matrix, bits=7, group_size=12
            )
        with self.assertRaises(ValueError):
            PackedGroupQuantBackend.encode(
                self.matrix,
                bits=7,
                group_size=16,
                scale_compression="gzip",
            )
        encoded = PackedGroupQuantBackend.encode(
            self.matrix, bits=7, group_size=16
        )
        corrupted = bytearray(encoded.to_bytes())
        corrupted[-1] ^= 1
        with self.assertRaises(ValueError):
            PackedGroupQuantBackend.from_bytes(corrupted)
        with self.assertRaises(ValueError):
            PackedGroupQuantBackend.from_bytes(encoded.to_bytes()[:-1])

    def test_decoder_rejects_metadata_that_declares_an_oversized_matrix(self):
        encoded = PackedGroupQuantBackend.encode(
            self.matrix, bits=7, group_size=16
        )
        metadata = dict(encoded.metadata)
        metadata["shape"] = [MAX_DECODED_MATRIX_ELEMENTS + 1, 1]
        with self.assertRaisesRegex(ValueError, "resource limit"):
            PackedGroupQuantBackend.decode(encoded.payload, metadata)

    def test_zlib_decoder_stops_when_scales_exceed_declared_bound(self):
        encoded = PackedGroupQuantBackend.encode(
            self.matrix, bits=7, group_size=16, scale_compression="zlib-9"
        )
        import zlib

        oversized_scales = zlib.compress(
            b"\0" * (encoded.metadata["scaleBytes"] + 1024), level=9
        )
        packed = encoded.payload[encoded.metadata["storedScaleBytes"] :]
        payload = oversized_scales + packed
        metadata = dict(encoded.metadata)
        metadata["storedScaleBytes"] = len(oversized_scales)
        metadata["payloadBytes"] = len(payload)
        metadata["payloadSha256"] = sha256_bytes(payload)
        with self.assertRaisesRegex(ValueError, "exceed"):
            PackedGroupQuantBackend.decode(payload, metadata)
