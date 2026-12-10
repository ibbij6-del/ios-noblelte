#!/usr/bin/env python3
"""Apply Samsung Galaxy Note 5 (SM-N920L, Exynos 7420 / noblelte) hardware adaptations
on top of the patched HEROLTE XNU source tree.

Every replacement uses strict assertions so nothing can silently be skipped during CI.
"""
import re
import sys
from pathlib import Path


def replace_exact(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    assert count == 1, f"[{label}] expected 1 match in {path}, found {count}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"OK [{label}] -> {path.name}")


NOBLELTE_TOUCH_C = r'''/*
 * NOBLELTE (Galaxy Note 5 SM-N920L, Exynos 7420) touchscreen: STMicro FTS
 * (fts5ad56 / stm,fts_touch) at 0x49 on HSI2C_7 0x14E10000 (pins GPJ1-0/1
 * at 0x14CE0000, function 2), INT on GPA1-6 (0x10580000 + 0x24 bit 6, active
 * low), verified from the phone's live BOOT DTB and Linux fts5ad56/fts_ts.c.
 *
 * Supplies on SM-N920L:
 *   tsp_io   = S2MPS15 LDO15 (reg 0x42, 1.85V = 0x2e, enable 0xc0) @ 0x66 on
 *              HSI2C_4 (0x13660000, pins GPG3-0/1 at 0x13470000+0x1c0 func 2).
 *   tsp_avdd = S2MPB02 LDO17 (reg 0x2e, 3.30V, enable 0x80) @ 0x59 on
 *              HSI2C_9 (0x13680000, pins GPD2-6/7 at 0x13470000+0x0e0 func 3).
 *
 * Unlike Galaxy S7 (Exynos 8890), S-Boot leaves HSI2C_4 in direct CPU mode, so
 * S2MPS15 is accessed over plain HSI2C without releasing any Exynos 8890 APM.
 * Boot-arg herotouch=0 disables.
 */
#if defined(ARM64_BOARD_CONFIG_HEROLTE)
#include <sys/param.h>
#include <sys/systm.h>
#include <kern/clock.h>
#include <kern/thread.h>
#include <kern/sched_prim.h>
#include <mach/mach_time.h>
#include <machine/machine_routines.h>
#include <pexpert/pexpert.h>

extern vm_offset_t ml_io_map(vm_offset_t, vm_size_t);
extern void sweet_hid_touch(int finger, int down, int x, int y);
extern volatile uint64_t noblelte_last_input_at;
void herolte_touch_probe(void);

/* Exported S7 APM stubs kept for link compatibility (unused on Exynos 7420). */
bool herolte_apm_pmic_read(uint8_t reg, uint8_t *value);
bool herolte_apm_pmic_write(uint8_t reg, uint8_t value);
bool herolte_apm_g3d_voltage(uint8_t value);
bool herolte_apm_mngs_voltage(uint8_t value);

bool
herolte_apm_pmic_read(__unused uint8_t reg, __unused uint8_t *value)
{
	return false;
}

bool
herolte_apm_pmic_write(__unused uint8_t reg, __unused uint8_t value)
{
	return false;
}

bool
herolte_apm_g3d_voltage(__unused uint8_t value)
{
	return false;
}

bool
herolte_apm_mngs_voltage(__unused uint8_t value)
{
	return false;
}

#define HT_ALIVE_PA     0x10580000u     /* GPA1 CON +0x20, DAT +0x24, PUD +0x28 */
#define HT_INT_BIT      (1u << 6)       /* GPA1-6 active low */
#define HT_PINS_PA      0x14ce0000u     /* GPJ1 CON +0x00, DAT +0x04, PUD +0x08 */
#define HT_HSI2C_PA     0x14e10000u     /* HSI2C_7 (touch) */
#define HT_ADDR         0x49u           /* STMicro fts_touch */

#define HT_BUS0_PINS_PA 0x13470000u     /* GPD2 +0x0e0 (HSI2C_9), GPG3 +0x1c0 (HSI2C_4) */
#define HT_PMIC_I2C_PA  0x13660000u     /* HSI2C_4 -> S2MPS15 @ 0x66 */
#define HT_SUB_I2C_PA   0x13680000u     /* HSI2C_9 -> S2MPB02 @ 0x59 */
#define S2MPS15_ADDR    0x66u
#define S2MPS15_L15CTRL 0x42u           /* tsp_io: 1.85V = 0x2e, enable bits [7:6] = 0xc0 */
#define S2MPS15_L15_1V85 0x2eu
#define S2MPB02_ADDR    0x59u
#define S2MPB02_L17CTRL 0x2eu           /* tsp_avdd: 3.3V, enable bit 7 = 0x80 */

#define HSI2C_CTL       0x00
#define HSI2C_FIFO_CTL  0x04
#define HSI2C_TRAILING  0x08
#define HSI2C_INT_EN    0x20
#define HSI2C_INT_STAT  0x24
#define HSI2C_FIFO_STAT 0x30
#define HSI2C_TX_DATA   0x34
#define HSI2C_RX_DATA   0x38
#define HSI2C_CONF      0x40
#define HSI2C_AUTO_CONF 0x44
#define HSI2C_TIMEOUT   0x48
#define HSI2C_TRANS     0x50
#define HSI2C_FS1       0x60
#define HSI2C_FS2       0x64
#define HSI2C_FS3       0x68
#define HSI2C_SLA       0x6c
#define HSI2C_ADDR      0x70

/* STMicro FTS5AD56 commands & event IDs (drivers/input/touchscreen/stm/fts5ad56/fts_ts.h) */
#define FTS_READ_ONE_EVENT      0x85u
#define FTS_CMD_SLEEPOUT        0x91u
#define FTS_CMD_SENSEON         0x93u
#define FTS_CMD_FLUSHBUFFER     0xA1u

#define FTS_EV_NO_EVENT         0x00u
#define FTS_EV_ENTER_POINTER    0x03u
#define FTS_EV_LEAVE_POINTER    0x04u
#define FTS_EV_MOTION_POINTER   0x05u
#define FTS_EV_ERROR            0x0Fu
#define FTS_EV_CONTROLLER_READY 0x10u

#define HT_FINGERS      10

static vm_offset_t ht_alive, ht_pins, ht_i2c, ht_amp_i2c, ht_sub_i2c;
static int ht_sleep;
static bool ht_down[HT_FINGERS];
static int ht_x[HT_FINGERS], ht_y[HT_FINGERS];
static unsigned ht_moves, ht_retries, ht_lost;

static uint32_t
ht_rd(vm_offset_t base, uint32_t off)
{
	uint32_t v = *(volatile uint32_t *)(base + off);
	__asm__ volatile ("dmb oshld" ::: "memory");
	return v;
}

static void
ht_wr(vm_offset_t base, uint32_t off, uint32_t v)
{
	__asm__ volatile ("dmb oshst" ::: "memory");
	*(volatile uint32_t *)(base + off) = v;
	__asm__ volatile ("dsb osh" ::: "memory");
}

static void
ht_msleep(unsigned ms)
{
	uint64_t deadline;
	clock_interval_to_deadline(ms, NSEC_PER_MSEC, &deadline);
	(void)assert_wait_deadline(&ht_sleep, THREAD_UNINT, deadline);
	thread_block(THREAD_CONTINUE_NULL);
}

static void
ht_bus_init_at(vm_offset_t i2c)
{
	ht_wr(i2c, HSI2C_CTL, 0x80000009u);
	ht_wr(i2c, HSI2C_CTL, 0x00000009u);
	ht_wr(i2c, HSI2C_TIMEOUT, 0);
	ht_wr(i2c, HSI2C_FS1, 0x78787800u);
	ht_wr(i2c, HSI2C_FS2, 0x3c007878u);
	ht_wr(i2c, HSI2C_FS3, 0x000100f0u);
	ht_wr(i2c, HSI2C_SLA, 0x3cu);
	ht_wr(i2c, HSI2C_TRAILING, 0xfu);
	ht_wr(i2c, HSI2C_CONF, 0x80000000u);
	ht_wr(i2c, HSI2C_INT_EN, 0);
}

static bool
ht_msg_at_stop(vm_offset_t i2c, uint8_t addr, bool receive, uint8_t *bytes, unsigned count, bool stop, bool log_err)
{
	uint32_t last = 0;
	bool xfer_done = false;
	unsigned done = 0;

	if (count == 0 || count > 32) {
		return false;
	}
	ht_wr(i2c, HSI2C_INT_STAT, ht_rd(i2c, HSI2C_INT_STAT));
	ht_wr(i2c, HSI2C_FIFO_CTL, 3u | (receive ? (1u << 4) : (1u << 16)));
	ht_wr(i2c, HSI2C_ADDR, (uint32_t)addr << 10);
	ht_wr(i2c, HSI2C_CTL, 9u | (receive ? 0x40u : 0x80u));
	ht_wr(i2c, HSI2C_INT_EN, 0xf80u | (receive ? 0x42u : 1u));
	ht_wr(i2c, HSI2C_AUTO_CONF, count | (receive ? 0x10000u : 0) | (stop ? 0x20000u : 0) | 0x80000000u);
	for (unsigned us = 0; us < 50000; us++) {
		uint32_t irq = ht_rd(i2c, HSI2C_INT_STAT);
		if (irq) {
			last |= irq;
			ht_wr(i2c, HSI2C_INT_STAT, irq);
		}
		if (irq & 0xf00u) {
			break;
		}
		if (irq & 0x80u) {
			xfer_done = true;
		}
		if (receive) {
			/* Exynos 7420 HSI2C: snapshot RX FIFO count before popping and wait >=5us
			 * between FIFO_STAT polls so APB pop latency never duplicates byte 0. */
			unsigned avail = (ht_rd(i2c, HSI2C_FIFO_STAT) >> 16) & 0x7fu;
			while (done < count && avail > 0) {
				bytes[done++] = (uint8_t)ht_rd(i2c, HSI2C_RX_DATA);
				avail--;
			}
		} else {
			unsigned tries = 0;
			while (done < count && tries < 32 && !(ht_rd(i2c, HSI2C_FIFO_STAT) & (1u << 7))) {
				ht_wr(i2c, HSI2C_TX_DATA, bytes[done++]);
				tries++;
			}
		}
		if (done == count && (xfer_done || (receive && stop))) {
			ht_wr(i2c, HSI2C_INT_EN, 0);
			if (!stop) {
				return true;
			}
			for (unsigned n = 0; n < 10000; n++) {
				if (!(ht_rd(i2c, HSI2C_TRANS) & (1u << 17))) {
					return true;
				}
				delay(1);
			}
			break;
		}
		delay(5);
	}
	static unsigned errors_logged;
	if (log_err && errors_logged++ < 16) {
		printf("NOBLELTE TOUCH: i2c %#x %s %u/%u failed int=%#x trans=%#x fifo=%#x\n",
		    addr, receive ? "rx" : "tx", done, count, last,
		    ht_rd(i2c, HSI2C_TRANS), ht_rd(i2c, HSI2C_FIFO_STAT));
	}
	ht_wr(i2c, HSI2C_INT_EN, 0);
	ht_bus_init_at(i2c);
	return false;
}

static bool
ht_msg_at(vm_offset_t i2c, uint8_t addr, bool receive, uint8_t *bytes, unsigned count, bool log_err)
{
	return ht_msg_at_stop(i2c, addr, receive, bytes, count, true, log_err);
}

static bool
ht_pmic_reg_rd(vm_offset_t i2c, uint8_t addr, uint8_t reg, uint8_t *out)
{
	return (ht_msg_at_stop(i2c, addr, false, &reg, 1, false, false) &&
	        ht_msg_at_stop(i2c, addr, true, out, 1, true, false)) ||
	       (ht_msg_at(i2c, addr, false, &reg, 1, true) &&
	        ht_msg_at(i2c, addr, true, out, 1, true));
}

static bool
ht_pmic_reg_wr(vm_offset_t i2c, uint8_t addr, uint8_t reg, uint8_t val)
{
	uint8_t buf[2] = { reg, val };
	return ht_msg_at(i2c, addr, false, buf, 2, true);
}

/* Enable tsp_io (S2MPS15 LDO15) and verify tsp_avdd (S2MPB02 LDO17). */
static void
ht_enable_supplies(void)
{
	vm_offset_t bus0 = ml_io_map(HT_BUS0_PINS_PA, 0x1000);
	vm_offset_t i2c4 = ml_io_map(HT_PMIC_I2C_PA, 0x1000);
	vm_offset_t i2c9 = ml_io_map(HT_SUB_I2C_PA, 0x1000);
	if (!bus0 || !i2c4 || !i2c9) {
		printf("NOBLELTE TOUCH: PMIC MMIO mapping failed\n");
		return;
	}
	/* hs_i2c4_bus: GPG3-0/1 (bus0 + 0x1c0) func 2, pull-up */
	ht_wr(bus0, 0x1c8, (ht_rd(bus0, 0x1c8) & ~0xfu) | 0xfu);
	ht_wr(bus0, 0x1c0, (ht_rd(bus0, 0x1c0) & ~0xffu) | 0x22u);
	ht_bus_init_at(i2c4);

	uint8_t id = 0, l15 = 0, l15_after = 0;
	if (ht_pmic_reg_rd(i2c4, S2MPS15_ADDR, 0x00, &id) &&
	    ht_pmic_reg_rd(i2c4, S2MPS15_ADDR, S2MPS15_L15CTRL, &l15)) {
		uint8_t want = (uint8_t)(((l15 & 0x3fu) ? (l15 & 0x3fu) : S2MPS15_L15_1V85) | 0xc0u);
		if ((l15 & 0xc0u) != 0xc0u) {
			(void)ht_pmic_reg_wr(i2c4, S2MPS15_ADDR, S2MPS15_L15CTRL, want);
			(void)ht_pmic_reg_rd(i2c4, S2MPS15_ADDR, S2MPS15_L15CTRL, &l15_after);
		} else {
			l15_after = l15;
		}
		printf("NOBLELTE TOUCH: S2MPS15 id=%#x LDO15(tsp_io) %#x -> %#x\n", id, l15, l15_after);
	} else {
		printf("NOBLELTE TOUCH: S2MPS15 read failed (i2c4)\n");
	}

	/* hs_i2c9_bus: GPD2-6/7 (bus0 + 0x0e0) func 3, pull-up */
	ht_wr(bus0, 0x0e8, (ht_rd(bus0, 0x0e8) & ~(0xfu << 12)) | (0xfu << 12));
	ht_wr(bus0, 0x0e0, (ht_rd(bus0, 0x0e0) & ~(0xffu << 24)) | (0x33u << 24));
	ht_bus_init_at(i2c9);

	uint8_t bid = 0, l17 = 0, l17_after = 0;
	if (ht_pmic_reg_rd(i2c9, S2MPB02_ADDR, 0x00, &bid) &&
	    ht_pmic_reg_rd(i2c9, S2MPB02_ADDR, S2MPB02_L17CTRL, &l17)) {
		if (!(l17 & 0x80u)) {
			(void)ht_pmic_reg_wr(i2c9, S2MPB02_ADDR, S2MPB02_L17CTRL, (uint8_t)(l17 | 0x80u));
			(void)ht_pmic_reg_rd(i2c9, S2MPB02_ADDR, S2MPB02_L17CTRL, &l17_after);
		} else {
			l17_after = l17;
		}
		printf("NOBLELTE TOUCH: S2MPB02 id=%#x LDO17(tsp_avdd) %#x -> %#x\n", bid, l17, l17_after);
	} else {
		printf("NOBLELTE TOUCH: S2MPB02 read failed (i2c9)\n");
	}
	ht_sub_i2c = i2c9;
	ht_msleep(30);
}

/* Exported for Note 5 audio driver (bsd/dev/herolte_gpu.c): S2MPS15 codec rails + MAX98505 @ 0x31 on HSI2C_0. */
bool noblelte_s2mps15_enable_codec_rails(void);
bool noblelte_s2mps15_enable_bt_clk32k(void);
bool noblelte_amp_i2c_read(uint8_t reg, uint8_t *out);
bool noblelte_amp_i2c_write(uint8_t reg, uint8_t val);

static unsigned ht_torch_level;

static bool
ht_sub_bus_ready(void)
{
	if (ht_sub_i2c) {
		return true;
	}
	vm_offset_t bus0 = ml_io_map(HT_BUS0_PINS_PA, 0x1000);
	vm_offset_t i2c9 = ml_io_map(HT_SUB_I2C_PA, 0x1000);
	if (!bus0 || !i2c9) {
		return false;
	}
	/* hs_i2c9_bus: GPD2-6/7 (bus0 + 0x0e0) func 3, pull-up */
	ht_wr(bus0, 0x0e8, (ht_rd(bus0, 0x0e8) & ~(0xfu << 12)) | (0xfu << 12));
	ht_wr(bus0, 0x0e0, (ht_rd(bus0, 0x0e0) & ~(0xffu << 24)) | (0x33u << 24));
	ht_bus_init_at(i2c9);
	ht_sub_i2c = i2c9;
	return true;
}

/* S2MPB02 @ 0x59 on HSI2C_9 LED flash/torch controller (drivers/leds/leds-s2mpb02.c). */
bool noblelte_torch_set(unsigned level);
unsigned noblelte_torch_get(void);

bool
noblelte_torch_set(unsigned level)
{
	if (level > 15u) {
		level = 15u;
	}
	if (!ht_sub_bus_ready()) {
		return false;
	}
	bool ok;
	if (level == 0u) {
		ok = ht_pmic_reg_wr(ht_sub_i2c, S2MPB02_ADDR, 0x12u, 0x00u) &&
		     ht_pmic_reg_wr(ht_sub_i2c, S2MPB02_ADDR, 0x13u, 0x00u);
	} else {
		/* FLED_CUR1 (0x14), FLED_TIME1 (0x15), FLED_CTRL1 (0x12)=0xC0 enable+torch, FLED_CTRL2 (0x13)=0x04 I2C */
		ok = ht_pmic_reg_wr(ht_sub_i2c, S2MPB02_ADDR, 0x14u, (uint8_t)level) &&
		     ht_pmic_reg_wr(ht_sub_i2c, S2MPB02_ADDR, 0x15u, 0x0fu) &&
		     ht_pmic_reg_wr(ht_sub_i2c, S2MPB02_ADDR, 0x12u, 0xc0u) &&
		     ht_pmic_reg_wr(ht_sub_i2c, S2MPB02_ADDR, 0x13u, 0x04u);
	}
	if (ok) {
		ht_torch_level = level;
	}
	printf("NOBLELTE TORCH: level=%u (%s)\n", level, ok ? "ok" : "I2C failed");
	return ok;
}

unsigned
noblelte_torch_get(void)
{
	return ht_torch_level;
}

bool
noblelte_s2mps15_enable_codec_rails(void)
{
	static vm_offset_t peric0, bus0, i2c4;
	if (!peric0) {
		peric0 = ml_io_map(0x13610000u, 0x1000);
	}
	if (!bus0) {
		bus0 = ml_io_map(HT_BUS0_PINS_PA, 0x1000);
	}
	if (!i2c4) {
		i2c4 = ml_io_map(HT_PMIC_I2C_PA, 0x1000);
	}
	if (!peric0 || !bus0 || !i2c4) {
		return false;
	}
	/* Ensure PCLK_HSI2C4 (ENABLE_PCLK_PERIC0 bit 10) is unmasked. */
	ht_wr(peric0, 0x900, ht_rd(peric0, 0x900) | (1u << 10));
	ht_wr(bus0, 0x1c8, (ht_rd(bus0, 0x1c8) & ~0xfu) | 0xfu);
	ht_wr(bus0, 0x1c0, (ht_rd(bus0, 0x1c0) & ~0xffu) | 0x22u);
	ht_bus_init_at(i2c4);

	/* LDO16 (0x43, VCC_1.8V_CODEC_PMIC) and LDO26 (0x4d, VDD_1.2V_CODEC / DCVDD). */
	uint8_t l16 = 0, l16_a = 0, l26 = 0, l26_a = 0;
	bool ok16 = ht_pmic_reg_rd(i2c4, S2MPS15_ADDR, 0x43u, &l16);
	if (ok16) {
		uint8_t want16 = (uint8_t)(((l16 & 0x3fu) ? (l16 & 0x3fu) : 0x2cu) | 0xc0u);
		if ((l16 & 0xc0u) != 0xc0u) {
			(void)ht_pmic_reg_wr(i2c4, S2MPS15_ADDR, 0x43u, want16);
		}
		(void)ht_pmic_reg_rd(i2c4, S2MPS15_ADDR, 0x43u, &l16_a);
	}
	bool ok26 = ht_pmic_reg_rd(i2c4, S2MPS15_ADDR, 0x4du, &l26);
	if (ok26) {
		uint8_t want26 = (uint8_t)(((l26 & 0x3fu) ? (l26 & 0x3fu) : 0x14u) | 0xc0u);
		if ((l26 & 0xc0u) != 0xc0u) {
			(void)ht_pmic_reg_wr(i2c4, S2MPS15_ADDR, 0x4du, want26);
		}
		(void)ht_pmic_reg_rd(i2c4, S2MPS15_ADDR, 0x4du, &l26_a);
	}
	printf("NOBLELTE AUDIO: S2MPS15 LDO16(1.8V) %#x->%#x LDO26(1.2V) %#x->%#x\n", l16, l16_a, l26, l26_a);
	ht_msleep(10);
	return ok16 && ok26;
}

bool
noblelte_s2mps15_enable_bt_clk32k(void)
{
	static vm_offset_t peric0, bus0, i2c4;
	uint8_t rtc = 0, rtc_a = 0;
	bool ok;
	if (!peric0) {
		peric0 = ml_io_map(0x13610000u, 0x1000);
	}
	if (!bus0) {
		bus0 = ml_io_map(HT_BUS0_PINS_PA, 0x1000);
	}
	if (!i2c4) {
		i2c4 = ml_io_map(HT_PMIC_I2C_PA, 0x1000);
	}
	if (!peric0 || !bus0 || !i2c4) {
		return false;
	}
	/* Ensure PCLK_HSI2C4 (ENABLE_PCLK_PERIC0 bit 10) is unmasked. */
	ht_wr(peric0, 0x900, ht_rd(peric0, 0x900) | (1u << 10));
	ht_wr(bus0, 0x1c8, (ht_rd(bus0, 0x1c8) & ~0xfu) | 0xfu);
	ht_wr(bus0, 0x1c0, (ht_rd(bus0, 0x1c0) & ~0xffu) | 0x22u);
	ht_bus_init_at(i2c4);

	ok = ht_pmic_reg_rd(i2c4, S2MPS15_ADDR, 0x0cu, &rtc);
	if (ok) {
		uint8_t want = (uint8_t)(rtc | 0x14u); /* bit 2: BT_EN32KHZ, bit 4: low-jitter */
		if (want != rtc) {
			ok = ht_pmic_reg_wr(i2c4, S2MPS15_ADDR, 0x0cu, want);
		}
		(void)ht_pmic_reg_rd(i2c4, S2MPS15_ADDR, 0x0cu, &rtc_a);
	}
	printf("NOBLELTE BT: S2MPS15 RTC_BUF(32kHz) %#x -> %#x\n", rtc, rtc_a);
	ht_msleep(10);
	return ok;
}

static bool
ht_amp_bus_ready(void)
{
	if (ht_amp_i2c) {
		return true;
	}
	vm_offset_t peric0 = ml_io_map(0x13610000u, 0x1000);
	vm_offset_t bus0 = ml_io_map(HT_BUS0_PINS_PA, 0x1000);
	vm_offset_t i2c0 = ml_io_map(0x13640000u, 0x1000);
	if (!peric0 || !bus0 || !i2c0) {
		return false;
	}
	/* PCLK_HSI2C0 = ENABLE_PCLK_PERIC0 (+0x900) bit 8; hs-i2c0-bus = GPD2-0/1 (bus0 + 0x0e0 func 2). */
	ht_wr(peric0, 0x900, ht_rd(peric0, 0x900) | (1u << 8));
	ht_wr(bus0, 0x0e8, ht_rd(bus0, 0x0e8) & ~0xfu);
	ht_wr(bus0, 0x0e0, (ht_rd(bus0, 0x0e0) & ~0xffu) | 0x22u);
	ht_bus_init_at(i2c0);
	ht_amp_i2c = i2c0;
	return true;
}

bool
noblelte_amp_i2c_read(uint8_t reg, uint8_t *out)
{
	if (!ht_amp_bus_ready()) {
		return false;
	}
	return ht_pmic_reg_rd(ht_amp_i2c, 0x31u, reg, out);
}

bool
noblelte_amp_i2c_write(uint8_t reg, uint8_t val)
{
	if (!ht_amp_bus_ready()) {
		return false;
	}
	return ht_pmic_reg_wr(ht_amp_i2c, 0x31u, reg, val);
}

static bool
fts_write(const uint8_t *cmd, unsigned len)
{
	uint8_t tmp[8];
	if (len == 0 || len > sizeof(tmp)) {
		return false;
	}
	for (unsigned i = 0; i < len; i++) {
		tmp[i] = cmd[i];
	}
	return ht_msg_at(ht_i2c, HT_ADDR, false, tmp, len, true);
}

static bool
fts_cmd(uint8_t op)
{
	return ht_msg_at(ht_i2c, HT_ADDR, false, &op, 1, true);
}

static bool
fts_read(const uint8_t *cmd, unsigned clen, uint8_t *data, unsigned dlen, bool log_err)
{
	uint8_t tmp[8];
	if (clen == 0 || clen > sizeof(tmp)) {
		return false;
	}
	for (unsigned attempt = 0; attempt < 6; attempt++) {
		if (attempt) {
			ht_retries++;
			delay(200);
		}
		for (unsigned i = 0; i < clen; i++) {
			tmp[i] = cmd[i];
		}
		if (ht_msg_at(ht_i2c, HT_ADDR, false, tmp, clen, log_err && attempt == 5) &&
		    ht_msg_at(ht_i2c, HT_ADDR, true, data, dlen, log_err && attempt == 5)) {
			return true;
		}
	}
	ht_lost++;
	return false;
}

static bool
fts_int_low(void)
{
	return !(ht_rd(ht_alive, 0x24) & HT_INT_BIT);
}

static void
ht_release_all(void)
{
	for (int t = 0; t < HT_FINGERS; t++) {
		if (ht_down[t]) {
			ht_down[t] = false;
			sweet_hid_touch(t, 0, ht_x[t], ht_y[t]);
		}
	}
}

static void
fts_arm_chip(void)
{
	static const uint8_t int_en[4] = { 0xB6, 0x00, 0x1C, 0x41 };
	(void)fts_cmd(FTS_CMD_SLEEPOUT);
	ht_msleep(15);
	(void)fts_cmd(FTS_CMD_SENSEON);
	ht_msleep(15);
	(void)fts_cmd(FTS_CMD_FLUSHBUFFER);
	ht_msleep(10);
	(void)fts_write(int_en, sizeof(int_en));
	ht_msleep(5);
}

/* Read and dispatch one 8-byte STMicro FTS event. Returns false when FIFO empty. */
static bool
fts_event(unsigned *lines)
{
	uint8_t op = FTS_READ_ONE_EVENT;
	uint8_t raw[9] = {0};
	if (!fts_read(&op, 1, raw, sizeof(raw), true)) {
		return false;
	}
	/* Verified live on SM-N920L: FTS5AD56 0x85 read returns 1 dummy byte at raw[0],
	 * followed by the real 8-byte event packet in raw[1..8]. */
	const uint8_t *e = raw + 1;
	if (e[0] == FTS_EV_NO_EVENT) {
		return false;
	}
	unsigned eid = e[0] & 0x0fu;
	if (eid == FTS_EV_ENTER_POINTER || eid == FTS_EV_MOTION_POINTER || eid == FTS_EV_LEAVE_POINTER) {
		noblelte_last_input_at = mach_absolute_time();
		int tid = (int)((e[0] >> 4) & 0x0fu);
		if (tid < 0 || tid >= HT_FINGERS) {
			return true;
		}
		unsigned rx = (unsigned)e[1] | (((unsigned)e[2] & 0x0fu) << 8);
		unsigned ry = (((unsigned)e[2] & 0xf0u) >> 4) | ((unsigned)e[3] << 4);
		/* Verified live on SM-N920L (64 user taps: raw_x=103..1325, raw_y=13..2549):
		 * STMicro FTS5AD56 outputs 1440 x 2560 panel pixels directly (1:1). */
		int x = (int)(rx >= 1440u ? 1439u : rx);
		int y = (int)(ry >= 2560u ? 2559u : ry);
		if (*lines < 64 && eid != FTS_EV_MOTION_POINTER) {
			(*lines)++;
			printf("NOBLELTE TOUCH: id=%d ev=%u raw=%u,%u -> %d,%d\n", tid, eid, rx, ry, x, y);
		}
		if (eid == FTS_EV_LEAVE_POINTER) {
			if (ht_down[tid]) {
				ht_down[tid] = false;
				sweet_hid_touch(tid, 0, ht_x[tid], ht_y[tid]);
			}
		} else {
			if (eid == FTS_EV_MOTION_POINTER) {
				ht_moves++;
			}
			ht_down[tid] = true;
			ht_x[tid] = x;
			ht_y[tid] = y;
			sweet_hid_touch(tid, 1, x, y);
		}
		return true;
	}
	if (e[0] == FTS_EV_CONTROLLER_READY) {
		printf("NOBLELTE TOUCH: controller ready event, re-arming sense\n");
		fts_arm_chip();
		return true;
	}
	if (e[0] == 0x11u || e[0] == 0x16u) {
		/* STMicro FTS sleep-out ready (0x11) / status event (0x16) */
		return true;
	}
	if (*lines < 64) {
		(*lines)++;
		printf("NOBLELTE TOUCH: ev %02x %02x %02x %02x %02x %02x %02x %02x\n",
		    e[0], e[1], e[2], e[3], e[4], e[5], e[6], e[7]);
	}
	return true;
}

static void
ht_thread(__unused void *arg, __unused wait_result_t wr)
{
	static const uint8_t id_cmd[3] = { 0xB6, 0x00, 0x07 };
	uint8_t id[7] = {0};
	unsigned lines = 0;

	ht_msleep(2000);
	printf("NOBLELTE TOUCH: GPJ1 con=%#x pud=%#x dat=%#x; GPA1 con=%#x dat=%#x\n",
	    ht_rd(ht_pins, 0), ht_rd(ht_pins, 8), ht_rd(ht_pins, 4),
	    ht_rd(ht_alive, 0x20), ht_rd(ht_alive, 0x24));

	/* GPJ1-0/1 to HSI2C_7 (function 2), pull-up enabled (as DTB hs-i2c7-bus). */
	ht_wr(ht_pins, 8, (ht_rd(ht_pins, 8) & ~0xfu) | 0xfu);
	ht_wr(ht_pins, 0, (ht_rd(ht_pins, 0) & ~0xffu) | 0x22u);
	/* GPA1-6 as input for active-low ATTN polling. */
	ht_wr(ht_alive, 0x20, ht_rd(ht_alive, 0x20) & ~(0xfu << 24));
	ht_bus_init_at(ht_i2c);

	bool ok = fts_read(id_cmd, sizeof(id_cmd), id, sizeof(id), false);
	if (!ok) {
		printf("NOBLELTE TOUCH: no ACK at 0x49 before supplies; enabling tsp_io/tsp_avdd\n");
		ht_enable_supplies();
		ht_bus_init_at(ht_i2c);
		ok = fts_read(id_cmd, sizeof(id_cmd), id, sizeof(id), true);
	}
	if (!ok) {
		printf("NOBLELTE TOUCH: STMicro FTS did not ACK at 0x49; stopping\n");
		return;
	}
	printf("NOBLELTE TOUCH: STMicro FTS chip id %02x %02x %02x %02x %02x %02x (expect 39 80/6c)\n",
	    id[1], id[2], id[3], id[4], id[5], id[6]);

	/* Drain any startup events, then SLEEPOUT + SENSEON + FLUSHBUFFER + INT_ENABLE. */
	for (unsigned n = 0; n < 16 && fts_event(&lines); n++) {
	}
	fts_arm_chip();
	for (unsigned n = 0; n < 16 && fts_event(&lines); n++) {
	}
	printf("NOBLELTE TOUCH: sensing active (INT=%d); polling every 5 ms\n", fts_int_low());

	unsigned failures = 0, ticks = 0, last_moves = 0, last_retries = 0, last_lost = 0;
	for (;;) {
		if (++ticks % 2000 == 0 && (ht_moves != last_moves || ht_retries != last_retries || ht_lost != last_lost)) {
			printf("NOBLELTE TOUCH: moves=%u i2c_retries=%u lost=%u\n", ht_moves, ht_retries, ht_lost);
			last_moves = ht_moves;
			last_retries = ht_retries;
			last_lost = ht_lost;
		}
		/* Poll whenever GPA1-6 is low, plus every 4th tick (~20ms) as safety net. */
		if (fts_int_low() || (ticks & 3u) == 0) {
			unsigned n = 0;
			while (n++ < 32 && fts_event(&lines)) {
			}
			if (fts_int_low() && ++failures >= 200) {
				printf("NOBLELTE TOUCH: INT stuck low; flushing FIFO\n");
				ht_release_all();
				(void)fts_cmd(FTS_CMD_FLUSHBUFFER);
				failures = 0;
			}
		} else {
			failures = 0;
		}
		ht_msleep(5);
	}
}

void
herolte_touch_probe(void)
{
	int enabled = 1;
	thread_t thread;

	PE_parse_boot_argn("herotouch", &enabled, sizeof(enabled));
	if (!enabled) {
		printf("NOBLELTE TOUCH: disabled\n");
		return;
	}
	ht_alive = ml_io_map(HT_ALIVE_PA, 0x1000);
	ht_pins = ml_io_map(HT_PINS_PA, 0x1000);
	ht_i2c = ml_io_map(HT_HSI2C_PA, 0x1000);
	if (!ht_alive || !ht_pins || !ht_i2c) {
		printf("NOBLELTE TOUCH: MMIO mapping failed\n");
		return;
	}
	if (kernel_thread_start(ht_thread, NULL, &thread) == KERN_SUCCESS) {
		thread_deallocate(thread);
	}
}
#endif /* ARM64_BOARD_CONFIG_HEROLTE */
'''


NOBLELTE_WIFI_BLOCK = r'''/*
 * NOBLELTE (Galaxy Note 5 SM-N920L, Exynos 7420) Wi-Fi PCIe1 bringup:
 * Broadcom BCM4359 on PCIe channel 1 (pcie1@157B0000, FSYS1), following Linux
 * drivers/pci/host/pci-exynos.c + pci-exynos7420.c + pci-exynos7420_cal.c
 * (24 MHz Gen1 PHY table) and the phone's live DTB.
 *
 *   herowifi=0 : disabled
 *   herowifi=1 : full Wi-Fi (wait for drop-zone fw.bin, train PCIe1, load fw + en0)
 *   herowifi=2 : PCIe1 diagnostic probe (no drop-zone wait; prints PCIe + ChipCommon IDs)
 */
extern void herolte_wifi_firmware(vm_offset_t cfg);

static void
hw_step(const char *what)
{
	static int slow = -1;
	if (slow < 0) {
		slow = 0;
		PE_parse_boot_argn("herowifislow", &slow, sizeof(slow));
	}
	printf("NOBLELTE WIFI: step: %s\n", what);
	if (slow) {
		hg_msleep(5000);
	}
}

/* Linux exynos_pcie_rd_own_conf / wr_own_conf on Exynos 7420: exit L1 around DBI access. */
static uint32_t
hw_dbi_rd(vm_offset_t elbi, vm_offset_t dbi, uint32_t off)
{
	hg_wr(elbi, 0x40, 1u);
	hg_wr(elbi, 0xf4, 0u);
	uint32_t v = hg_rd(dbi, off);
	hg_wr(elbi, 0xf4, 1u);
	hg_wr(elbi, 0x40, 0u);
	return v;
}

static void
hw_dbi_wr(vm_offset_t elbi, vm_offset_t dbi, uint32_t off, uint32_t v)
{
	hg_wr(elbi, 0x40, 1u);
	hg_wr(elbi, 0xf4, 0u);
	hg_wr(dbi, off, v);
	hg_wr(elbi, 0xf4, 1u);
	hg_wr(elbi, 0x40, 0u);
}

/* drivers/pci/host/pci-exynos7420_cal.c: 24 MHz Gen1 PHY config */
static void
hw_phy_config_7420(vm_offset_t phy, vm_offset_t pcs, vm_offset_t sys, vm_offset_t elbi)
{
	static const uint8_t cmn[26] = {
		0x01, 0x0F, 0xA6, 0x71, 0x90, 0x62, 0x20, 0x00, 0x00, 0xA7, 0x0A,
		0x37, 0x20, 0x08, 0xEF, 0xFC, 0x96, 0x14, 0x00, 0x10, 0x68, 0x01,
		0x00, 0x00, 0x04, 0x20
	};
	static const uint8_t trsv[41] = {
		0x31, 0xF4, 0xF4, 0x80, 0x25, 0x40, 0xC0, 0x03, 0x35, 0x55, 0x4C,
		0xC3, 0x10, 0x54, 0x70, 0xC5, 0x00, 0x2F, 0x44, 0xA4, 0x00, 0x3B,
		0x34, 0xA7, 0x64, 0x00, 0x1F, 0x83, 0x1B, 0x01, 0xE0, 0x00, 0x00,
		0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1D, 0x00
	};
	hg_wr(sys, 0x65c, hg_rd(sys, 0x65c) & ~(3u << 4));
	hg_wr(sys, 0x65c, (hg_rd(sys, 0x65c) & ~(3u << 2)) | (1u << 2));

	/* pcs_g_rst */
	hg_wr(elbi, 0x130, 1u);
	delay(10);
	hg_wr(elbi, 0x130, 0u);
	delay(10);

	/* pma_init_rst */
	hg_wr(elbi, 0x134, 1u);
	delay(10);
	hg_wr(elbi, 0x134, 0u);
	delay(10);

	for (unsigned i = 0; i < sizeof(cmn); i++) {
		hg_wr(phy, i * 4u, cmn[i]);
	}
	for (unsigned i = 0; i < sizeof(trsv); i++) {
		hg_wr(phy, (0x30u + i) * 4u, trsv[i]);
	}
	hg_wr(pcs, 0xe4, 2u);

	/* PCIE_PHY CMN_RST */
	hg_wr(sys, 0x65c, hg_rd(sys, 0x65c) & ~(1u << 7));
	hg_wr(sys, 0x65c, hg_rd(sys, 0x65c) | (1u << 7));
	delay(20);
	hg_wr(sys, 0x65c, hg_rd(sys, 0x65c) & ~(1u << 7));
}

static void
hw_phy_clocks_7420(vm_offset_t cmu, bool on)
{
	/* phyclk_pcie_wifi1_tx0_gated (bit 12) & rx0_gated (bit 8) */
	const uint32_t bits = (1u << 12) | (1u << 8);
	if (on) {
		hg_wr(cmu, 0x208, hg_rd(cmu, 0x208) | bits);
		hg_wr(cmu, 0xa08, hg_rd(cmu, 0xa08) | bits);
	} else {
		hg_wr(cmu, 0xa08, hg_rd(cmu, 0xa08) & ~bits);
		hg_wr(cmu, 0x208, hg_rd(cmu, 0x208) & ~bits);
	}
}

static void
hw_setup_rc_7420(vm_offset_t elbi, vm_offset_t dbi)
{
	hw_dbi_wr(elbi, dbi, 0x8bc, 1u);                                           /* DBI_RO_WR_EN */
	uint32_t id = hw_dbi_rd(elbi, dbi, 0x00);
	hw_dbi_wr(elbi, dbi, 0x00, (0xA575u << 16) | (id & 0xffffu));              /* EXYNOS7420_PCIE1_DEV_ID */
	hw_dbi_wr(elbi, dbi, 0x710, (hw_dbi_rd(elbi, dbi, 0x710) & ~(0x3fu << 16)) | (1u << 16));
	hw_dbi_wr(elbi, dbi, 0x80c, (hw_dbi_rd(elbi, dbi, 0x80c) & ~(0x1ffu << 8)) | (1u << 8));
	hw_dbi_wr(elbi, dbi, 0x7c, (hw_dbi_rd(elbi, dbi, 0x7c) & 0xfffffc00u) | (7u << 15) | (1u << 4) | 2u);
	hw_dbi_wr(elbi, dbi, 0xb40, 0x18u);                                        /* 24 MHz aux clock */
	hw_dbi_wr(elbi, dbi, 0x44, 0u);
	hw_dbi_wr(elbi, dbi, 0x10, 4u);
	hw_dbi_wr(elbi, dbi, 0x14, 4u);
	hw_dbi_wr(elbi, dbi, 0x18, (hw_dbi_rd(elbi, dbi, 0x18) & 0xff000000u) | 0x00010100u);
	hw_dbi_wr(elbi, dbi, 0x20, 0x1ff01c00u);                                   /* MEM window 0x1c000000..0x1fffffff */
	hw_dbi_wr(elbi, dbi, 0x04, (hw_dbi_rd(elbi, dbi, 0x04) & 0xffff0000u) | 0x107u);
	hw_dbi_wr(elbi, dbi, 0x80, hw_dbi_rd(elbi, dbi, 0x80) | (1u << 5));
	hw_dbi_wr(elbi, dbi, 0xa0, (hw_dbi_rd(elbi, dbi, 0xa0) & ~0xfu) | 1u);     /* Gen1 */
}

static void
hg_wifi_thread(__unused void *arg, __unused wait_result_t wr)
{
	int mode = 1;
	PE_parse_boot_argn("herowifi", &mode, sizeof(mode));
	if (mode == 1) {
		extern bool herolte_wifi_files_ready(void);
		unsigned waited = 0;
		while (!herolte_wifi_files_ready() && waited < 120000) {
			hg_msleep(250);
			waited += 250;
		}
		printf("NOBLELTE WIFI: drop files ready=%d after %u ms\n", herolte_wifi_files_ready(), waited);
	} else {
		hg_msleep(3000);
		printf("NOBLELTE WIFI: diagnostic PCIe1 probe mode (herowifi=%d)\n", mode);
	}

	vm_offset_t pins = ml_io_map(0x14870000u, 0x1000);
	vm_offset_t cmu  = ml_io_map(0x156e0000u, 0x1000);
	vm_offset_t top1 = ml_io_map(0x105e0000u, 0x1000);
	vm_offset_t pmu  = ml_io_map(0x105c0000u, 0x1000);
	vm_offset_t elbi = ml_io_map(0x15660000u, 0x1000);
	vm_offset_t phy  = ml_io_map(0x15630000u, 0x1000);
	vm_offset_t sys  = ml_io_map(0x10052000u, 0x1000);
	vm_offset_t dbi  = ml_io_map(0x157b0000u, 0x1000);
	vm_offset_t pcs  = ml_io_map(0x156f0000u, 0x1000);
	vm_offset_t cfg  = ml_io_map(0x1c000000u, 0x1000);
	if (!pins || !cmu || !top1 || !pmu || !elbi || !phy || !sys || !dbi || !pcs || !cfg) {
		printf("NOBLELTE WIFI: MMIO mapping failed\n");
		return;
	}

	printf("NOBLELTE WIFI: fsys1 aclk=%#x pclk=%#x sclk11=%#x sclk12=%#x sclk13=%#x; top1=%#x/%#x\n",
	    hg_rd(cmu, 0x800), hg_rd(cmu, 0x900), hg_rd(cmu, 0xa04), hg_rd(cmu, 0xa08), hg_rd(cmu, 0xa0c),
	    hg_rd(top1, 0xa28), hg_rd(top1, 0xa2c));

	hw_step("pins & WL_REG_ON");
	/* pinctrl@14870000:
	 *   gpf0-6 (+0x020): pcie1_clkreq  (func 2, pud 0, drv 3)
	 *   gpf4-6 (+0x0a0): WL_REG_ON     (func 1, pud 0, drv 3, HIGH)
	 *   gpg2-0 (+0x100): pcie1_perst   (func 1, pud 0, drv 3, LOW initially)
	 *   gpg2-2 (+0x100): pcie1_reset   (func 2, pud 3 = clear) */
	hg_wr(pins, 0x028, hg_rd(pins, 0x028) & ~(3u << 12));
	hg_wr(pins, 0x02c, (hg_rd(pins, 0x02c) & ~(3u << 12)) | (3u << 12));
	hg_wr(pins, 0x020, (hg_rd(pins, 0x020) & ~(0xfu << 24)) | (2u << 24));

	hg_wr(pins, 0x104, hg_rd(pins, 0x104) & ~1u);                              /* PERST low */
	hg_wr(pins, 0x108, (hg_rd(pins, 0x108) & ~(3u | (3u << 4))) | (3u << 4));  /* gpg2-0 pud=0, gpg2-2 pud=3 */
	hg_wr(pins, 0x10c, (hg_rd(pins, 0x10c) & ~3u) | 3u);
	hg_wr(pins, 0x100, (hg_rd(pins, 0x100) & ~(0xfu | (0xfu << 8))) | 1u | (2u << 8));

	hg_wr(pins, 0x0a8, hg_rd(pins, 0x0a8) & ~(3u << 12));
	hg_wr(pins, 0x0ac, (hg_rd(pins, 0x0ac) & ~(3u << 12)) | (3u << 12));
	hg_wr(pins, 0x0a0, (hg_rd(pins, 0x0a0) & ~(0xfu << 24)) | (1u << 24));
	hg_wr(pins, 0x0a4, hg_rd(pins, 0x0a4) | (1u << 6));                        /* WL_REG_ON high */
	hg_msleep(200);

	hw_step("FSYS1 PCIe1 clocks");
	hg_wr(top1, 0xa28, hg_rd(top1, 0xa28) | (1u << 0) | (1u << 8));
	hg_wr(top1, 0xa2c, hg_rd(top1, 0xa2c) | (1u << 24));
	hg_wr(cmu, 0x204, hg_rd(cmu, 0x204) | (1u << 16));
	hg_wr(cmu, 0x800, hg_rd(cmu, 0x800) | (1u << 24) | (1u << 21) | (0x1fu << 9));
	hg_wr(cmu, 0x900, hg_rd(cmu, 0x900) | (1u << 31) | (1u << 29) | (1u << 28) | (1u << 22));
	hg_wr(cmu, 0xa04, hg_rd(cmu, 0xa04) | (1u << 16) | (1u << 12) | (1u << 8) | (1u << 0));
	hg_wr(cmu, 0xa0c, hg_rd(cmu, 0xa0c) | (1u << 28));

	hw_step("PHY power on");
	hg_wr(pmu, 0x71c, 1u);
	hg_wr(phy, 0x15u * 4u, hg_rd(phy, 0x15u * 4u) & ~(0xfu << 3));
	hg_wr(phy, 0x4eu * 4u, 0u);
	hg_wr(phy, 0x4fu * 4u, 0u);

	hw_step("link train");
	uint32_t state = 0;
	bool up = false;
	for (unsigned attempt = 1; attempt <= 10 && !up; attempt++) {
		if (attempt > 1) {
			/* pcie1_reset pulse on gpg2-2 (pud 1 -> 20us -> pud 3) */
			hg_wr(pins, 0x108, (hg_rd(pins, 0x108) & ~(3u << 4)) | (1u << 4));
			delay(20);
			hg_wr(pins, 0x108, (hg_rd(pins, 0x108) & ~(3u << 4)) | (3u << 4));
		}
		hg_wr(pins, 0x104, hg_rd(pins, 0x104) | 1u);                       /* PERST high */
		hg_msleep(20);
		hg_wr(elbi, 0xf4, 1u);                                             /* APP_REQ_EXIT_L1_MODE */
		hg_wr(elbi, 0xf0, 1u);                                             /* CORE_RESETN_DISABLE */
		hg_wr(cmu, 0xf00, hg_rd(cmu, 0xf00) | 1u);
		hw_phy_config_7420(phy, pcs, sys, elbi);
		hw_phy_clocks_7420(cmu, true);
		hg_wr(elbi, 0x18, hg_rd(elbi, 0x18) & ~(1u << 1));                 /* PCIE_SW_WAKE */
		hg_wr(elbi, 0x38, 1u);                                             /* PCIE_L1_BUG_FIX_ENABLE */
		hw_setup_rc_7420(elbi, dbi);
		hg_wr(elbi, 0x2c, 1u);                                             /* LTSSM enable */
		for (unsigned t = 0; t < 5000; t++) {
			state = hg_rd(elbi, 0x74) & 0x1fu;
			if (state >= 0x0du && state <= 0x15u) {
				up = true;
				break;
			}
			delay(10);
		}
		if (up) {
			hg_msleep(2);
			uint32_t dstate = hg_rd(elbi, 0x88) & 7u;
			if (dstate == 4u) {
				up = false;
			}
		}
		printf("NOBLELTE WIFI: try %u: state=%#x link=%#x dstate=%#x rc_id=%#x\n",
		    attempt, state, hg_rd(elbi, 0x74), hg_rd(elbi, 0x88) & 7u, hw_dbi_rd(elbi, dbi, 0));
		if (!up) {
			hg_wr(pins, 0x104, hg_rd(pins, 0x104) & ~1u);              /* PERST low */
			hg_wr(elbi, 0x2c, 0u);
			hw_phy_clocks_7420(cmu, false);
			hg_msleep(10);
		}
	}
	if (!up) {
		printf("NOBLELTE WIFI: PCIe1 link did not come up\n");
		return;
	}

	/* Keep link out of L1 during cfg/mmio/msgbuf traffic */
	hg_wr(elbi, 0x40, 1u);
	hg_wr(elbi, 0xf4, 0u);

	hw_step("iATU & chip ID");
	/* Outbound window 0: CFG0 for bus 1 at 0x1c000000..0x1c000fff */
	hg_wr(dbi, 0x900, 0u);
	hg_wr(dbi, 0x904, 4u);
	hg_wr(dbi, 0x90c, 0x1c000000u);
	hg_wr(dbi, 0x910, 0u);
	hg_wr(dbi, 0x914, 0x1c000fffu);
	hg_wr(dbi, 0x918, 1u << 24);
	hg_wr(dbi, 0x91c, 0u);
	hg_wr(dbi, 0x908, 1u << 31);
	printf("NOBLELTE WIFI: chip id %#x class %#x bar0 %#x bar2 %#x\n",
	    hg_rd(cfg, 0), hg_rd(cfg, 8), hg_rd(cfg, 0x10), hg_rd(cfg, 0x18));

	hg_wr(cfg, 0x10, ~0u);
	hg_wr(cfg, 0x18, ~0u);
	printf("NOBLELTE WIFI: bar0 mask %#x bar2 mask %#x\n", hg_rd(cfg, 0x10), hg_rd(cfg, 0x18));

	/* Outbound window 1: MEM 0x1c100000..0x1c7fffff */
	hg_wr(dbi, 0x900, 1u);
	hg_wr(dbi, 0x904, 0u);
	hg_wr(dbi, 0x90c, 0x1c100000u);
	hg_wr(dbi, 0x910, 0u);
	hg_wr(dbi, 0x914, 0x1c7fffffu);
	hg_wr(dbi, 0x918, 0x1c100000u);
	hg_wr(dbi, 0x91c, 0u);
	hg_wr(dbi, 0x908, 1u << 31);

	hg_wr(cfg, 0x10, 0x1c100000u);
	hg_wr(cfg, 0x14, 0u);
	hg_wr(cfg, 0x18, 0x1c400000u);
	hg_wr(cfg, 0x1c, 0u);
	hg_wr(cfg, 0x04, hg_rd(cfg, 0x04) | 2u);
	hg_wr(cfg, 0x80, 0x18000000u);
	printf("NOBLELTE WIFI: bar0 %#x bar2 %#x cmd %#x win %#x\n",
	    hg_rd(cfg, 0x10), hg_rd(cfg, 0x18), hg_rd(cfg, 0x04), hg_rd(cfg, 0x80));

	if (mode == 2) {
		vm_offset_t regs = ml_io_map(0x1c100000u, 0x8000);
		if (regs) {
			uint32_t cc = hg_rd(regs, 0);
			printf("NOBLELTE WIFI: ChipCommon chip=%#x (id=%#x rev=%u) cap=%#x\n",
			    cc, cc & 0xffffu, (cc >> 16) & 0xfu, hg_rd(regs, 4));
		}
		return;
	}
	hw_step("firmware");
	herolte_wifi_firmware(cfg);
}

'''



NOBLELTE_POWER_BLOCK = r'''/*
 * NOBLELTE (Galaxy Note 5 SM-N920L, Exynos 7420) TMU thermal protection,
 * screen-off Cortex-A57 parking, and real PMU hardware halt/restart:
 *   - 4x Exynos 7420 TMUs (0x10060000 big, 0x10064000 little, 0x10068000 GPU,
 *     0x1006c000 ISP) use 9-bit TRIMINFO [8:0] = 25C, [17:9] = 85C and 9-bit
 *     CURRENT_TEMP0 (+0x40) [8:0].
 *   - Parks all 4 Cortex-A57 big cores via sched_perfcontrol_update_recommended_cores(0x0f)
 *     whenever screen is off (>2 s) or SoC >= herohot (default 72 C; unpark < 64 C).
 *   - Emergency thermal shutdown at >= 96 C x3 via PS_HOLD (0x105c330c bit 8 low).
 *   - Also wires PE_halt_restart so shutdown/reboot never spins while(1).
 */
extern int (*PE_halt_restart)(unsigned int type);
extern void sched_perfcontrol_update_recommended_cores(uint32_t recommended_cores);

/* Constants from iokit/IOKit/IOPlatformExpert.h (C++ header). */
#define NOBLE_PE_HALT_CPU     0u
#define NOBLE_PE_RESTART_CPU  1u
#define NOBLE_PE_UPS_HALT_CPU 3u

static vm_offset_t noble_halt_pmu;

static int
noblelte_halt_restart(unsigned int type)
{
	if (!noble_halt_pmu) {
		return -1;
	}
	if (type == NOBLE_PE_RESTART_CPU) {
		hg_wr(noble_halt_pmu, 0x0400u, 1u); /* EXYNOS7420_SWRESET */
		for (;;) {}
	}
	if (type == NOBLE_PE_HALT_CPU || type == NOBLE_PE_UPS_HALT_CPU) {
		uint32_t ps = hg_rd(noble_halt_pmu, 0x330cu);
		hg_wr(noble_halt_pmu, 0x330cu, ps & ~(1u << 8)); /* EXYNOS7420_PS_HOLD_CONTROL */
		for (;;) {}
	}
	return -1;
}

static const uint32_t noble_tmu_pa[4] = { 0x10060000u, 0x10064000u, 0x10068000u, 0x1006c000u };

static void
noblelte_power_thread(__unused void *arg, __unused wait_result_t wr)
{
	uint32_t hot = 72, tmu_on = 1;
	PE_parse_boot_argn("herohot", &hot, sizeof(hot));
	PE_parse_boot_argn("herotmu", &tmu_on, sizeof(tmu_on));
	uint32_t cool = hot > 8u ? hot - 8u : 0u;

	vm_offset_t pmu = ml_io_map(0x105c0000u, 0x4000u);
	vm_offset_t tmu[4] = { 0 };
	int e25[4] = { 0 }, e85[4] = { 0 };
	unsigned sensors = 0;
	for (unsigned i = 0; tmu_on && i < 4; i++) {
		tmu[i] = ml_io_map(noble_tmu_pa[i], 0x200u);
		if (!tmu[i]) {
			continue;
		}
		uint32_t trim = 0;
		for (unsigned retry = 0; retry < 5 && trim == 0; retry++) {
			trim = hg_rd(tmu[i], 0x00u);
			if (trim == 0) {
				hg_msleep(2);
			}
		}
		e25[i] = (int)(trim & 0x1ffu);
		e85[i] = (int)((trim >> 9) & 0x1ffu);
		if (e25[i] > 0 && e25[i] < 400) {
			sensors |= (1u << i);
		}
		printf("NOBLELTE TMU: %#x trim=%#x (9-bit e25=%d e85=%d)%s\n",
		    noble_tmu_pa[i], trim, e25[i], e85[i], (sensors & (1u << i)) ? "" : " (unused)");
	}
	printf("NOBLELTE POWER: parking A57s on screen-off or SoC >= %u C (restore < %u C)\n", hot, cool);

	bool parked = false, hot_now = false;
	unsigned crit_cnt = 0;
	uint64_t last_log = 0;
	int seen_max = -1000;
	for (;;) {
		hg_msleep(500);
		uint64_t now = mach_absolute_time(), off = herolte_screen_off_at, ns = 0;
		if (off != 0 && now > off) {
			absolutetime_to_nanoseconds(now - off, &ns);
		}
		bool screen_off = (off != 0 && ns > 2ull * NSEC_PER_SEC);
		int c[4] = { -1000, -1000, -1000, -1000 }, top = -1000;
		for (unsigned i = 0; i < 4; i++) {
			if (!(sensors & (1u << i))) {
				continue;
			}
			int code = (int)(hg_rd(tmu[i], 0x40u) & 0x1ffu);
			if (code == 0) {
				continue;
			}
			int t = (e85[i] > e25[i] + 20)
			    ? ((code - e25[i]) * 60 / (e85[i] - e25[i]) + 25)
			    : (code - e25[i] + 25);
			if (t > 0 && t < 130) {
				c[i] = t;
				if (t > top) {
					top = t;
				}
			}
		}
		if (top > seen_max) {
			seen_max = top;
		}
		herolte_soc_top_c = top;
		if (top > -1000) {
			if (top >= (int)hot) {
				hot_now = true;
			} else if (top < (int)cool) {
				hot_now = false;
			}
			if (top >= 96) {
				if (++crit_cnt >= 3 && pmu) {
					printf("NOBLELTE POWER: EMERGENCY THERMAL SHUTDOWN (%d C)!\n", top);
					hg_wr(pmu, 0x330cu, hg_rd(pmu, 0x330cu) & ~(1u << 8));
				}
			} else {
				crit_cnt = 0;
			}
		}
		bool want_park = screen_off || hot_now;
		if (want_park != parked) {
			parked = want_park;
			sched_perfcontrol_update_recommended_cores(parked ? 0x0fu : 0xffu);
			printf("NOBLELTE POWER: %s (%#x) (screen %s%s, SoC %d C)\n",
			    parked ? "parked A57 cores" : "restored 8 cores",
			    parked ? 0x0fu : 0xffu,
			    screen_off ? "off" : "on", hot_now ? ", hot" : "", top);
		}
		uint64_t since = 0;
		absolutetime_to_nanoseconds(now - last_log, &since);
		if (last_log == 0 || since > 30ull * NSEC_PER_SEC) {
			last_log = now;
			int b = herolte_fg_temp_dc;
			printf("NOBLELTE POWER: SoC %d C (big %d little %d gpu %d isp %d; max %d) batt %d.%u C cores=%#x screen=%s\n",
			    top, c[0], c[1], c[2], c[3], seen_max, b / 10, (unsigned)(b < 0 ? -b : b) % 10,
			    parked ? 0x0fu : 0xffu, off ? "off" : "on");
			seen_max = -1000;
		}
	}
}

'''

NOBLELTE_AUDIO_TABLE_H = r'''/* Note 5 (SM-N920L, Exynos 7420) WM1840 (Clearwater) and MAX98505 live speaker tables at 48 kHz (24 MHz MCLK1). */
static const uint16_t ha_codec_table[][2] = {
	{ 0x21, 0x1000 },
	{ 0x23, 0x1000 },
	{ 0x31, 0x100 },
	{ 0x32, 0x100 },
	{ 0x61, 0x1ff },
	{ 0x62, 0x1ff },
	{ 0x63, 0x1ff },
	{ 0x64, 0x1ff },
	{ 0x66, 0x1ff },
	{ 0x67, 0x1ff },
	{ 0x68, 0x1ff },
	{ 0x69, 0x1ff },
	{ 0x6a, 0x1ff },
	{ 0x6b, 0x1ff },
	{ 0x91, 0x7fff },
	{ 0x100, 0x41 },
	{ 0x101, 0x446 },
	{ 0x102, 0x3 },
	{ 0x103, 0x11 },
	{ 0x104, 0x11 },
	{ 0x10a, 0x3 },
	{ 0x10b, 0x11 },
	{ 0x10c, 0x11 },
	{ 0x112, 0x445 },
	{ 0x113, 0x11 },
	{ 0x114, 0x3 },
	{ 0x11b, 0x11 },
	{ 0x11c, 0x3 },
	{ 0x120, 0x404 },
	{ 0x122, 0x0 },
	{ 0x149, 0x0 },
	{ 0x14a, 0x0 },
	{ 0x152, 0x0 },
	{ 0x153, 0x0 },
	{ 0x154, 0x0 },
	{ 0x155, 0x0 },
	{ 0x156, 0x0 },
	{ 0x172, 0x80bb },
	{ 0x173, 0x1 },
	{ 0x174, 0x2 },
	{ 0x175, 0xf06 },
	{ 0x176, 0x1 },
	{ 0x177, 0x281 },
	{ 0x178, 0x0 },
	{ 0x179, 0x0 },
	{ 0x181, 0x0 },
	{ 0x182, 0x0 },
	{ 0x183, 0x0 },
	{ 0x184, 0x0 },
	{ 0x185, 0x0 },
	{ 0x186, 0x0 },
	{ 0x187, 0x1 },
	{ 0x189, 0x0 },
	{ 0x18a, 0xc },
	{ 0x192, 0x80bb },
	{ 0x193, 0x1 },
	{ 0x194, 0x2 },
	{ 0x195, 0xf06 },
	{ 0x196, 0x1 },
	{ 0x197, 0x281 },
	{ 0x198, 0x0 },
	{ 0x199, 0x0 },
	{ 0x1a1, 0x0 },
	{ 0x1a2, 0x0 },
	{ 0x1a3, 0x0 },
	{ 0x1a4, 0x0 },
	{ 0x1a5, 0x0 },
	{ 0x1a6, 0x0 },
	{ 0x1a7, 0x1 },
	{ 0x1a9, 0x0 },
	{ 0x1aa, 0xc },
	{ 0x1b2, 0x8008 },
	{ 0x1b3, 0x18 },
	{ 0x1b4, 0x7d },
	{ 0x1b5, 0x6 },
	{ 0x1b6, 0x40 },
	{ 0x1b7, 0x281 },
	{ 0x1b8, 0x0 },
	{ 0x1b9, 0x10 },
	{ 0x1c1, 0x0 },
	{ 0x1c2, 0x0 },
	{ 0x1c3, 0x0 },
	{ 0x1c4, 0x0 },
	{ 0x1c5, 0x0 },
	{ 0x1c6, 0x0 },
	{ 0x1c7, 0x1 },
	{ 0x1c9, 0x0 },
	{ 0x1ca, 0xc },
	{ 0x200, 0x6 },
	{ 0x20b, 0x400 },
	{ 0x210, 0x184 },
	{ 0x213, 0x3e4 },
	{ 0x218, 0x64 },
	{ 0x219, 0x1a4 },
	{ 0x21a, 0x64 },
	{ 0x21b, 0x64 },
	{ 0x225, 0x1406 },
	{ 0x226, 0x1406 },
	{ 0x227, 0x1406 },
	{ 0x228, 0x1406 },
	{ 0x229, 0x1406 },
	{ 0x22a, 0x1406 },
	{ 0x232, 0x4 },
	{ 0x238, 0x4 },
	{ 0x293, 0x80 },
	{ 0x29c, 0x8048 },
	{ 0x2a3, 0x1722 },
	{ 0x2a4, 0x9f },
	{ 0x2a6, 0x3f3f },
	{ 0x2a7, 0x3f3f },
	{ 0x2a8, 0x333c },
	{ 0x2a9, 0x252b },
	{ 0x2ab, 0x41 },
	{ 0x2c2, 0x2 },
	{ 0x2c6, 0x18 },
	{ 0x2c8, 0x3 },
	{ 0x2d3, 0x3 },
	{ 0x309, 0x22 },
	{ 0x30c, 0x2 },
	{ 0x310, 0xc80 },
	{ 0x311, 0x180 },
	{ 0x312, 0x500 },
	{ 0x314, 0x80 },
	{ 0x315, 0x180 },
	{ 0x318, 0x1080 },
	{ 0x319, 0x180 },
	{ 0x31a, 0x500 },
	{ 0x31c, 0x80 },
	{ 0x31d, 0x180 },
	{ 0x320, 0x1c80 },
	{ 0x321, 0x180 },
	{ 0x322, 0x500 },
	{ 0x324, 0x80 },
	{ 0x325, 0x180 },
	{ 0x329, 0x180 },
	{ 0x32a, 0x500 },
	{ 0x32d, 0x180 },
	{ 0x331, 0x180 },
	{ 0x332, 0x500 },
	{ 0x335, 0x180 },
	{ 0x339, 0x180 },
	{ 0x33a, 0x500 },
	{ 0x33d, 0x180 },
	{ 0x409, 0x22 },
	{ 0x410, 0x80 },
	{ 0x411, 0x380 },
	{ 0x413, 0x1 },
	{ 0x414, 0x80 },
	{ 0x415, 0x380 },
	{ 0x417, 0x2 },
	{ 0x418, 0x1080 },
	{ 0x419, 0x380 },
	{ 0x41b, 0x4 },
	{ 0x41c, 0x80 },
	{ 0x41d, 0x380 },
	{ 0x41f, 0x8 },
	{ 0x420, 0x1080 },
	{ 0x421, 0x380 },
	{ 0x423, 0x10 },
	{ 0x424, 0x80 },
	{ 0x425, 0x380 },
	{ 0x427, 0x20 },
	{ 0x429, 0x380 },
	{ 0x42b, 0x40 },
	{ 0x42d, 0x380 },
	{ 0x42f, 0x80 },
	{ 0x431, 0x380 },
	{ 0x433, 0x100 },
	{ 0x435, 0x380 },
	{ 0x437, 0x200 },
	{ 0x439, 0x380 },
	{ 0x43b, 0x400 },
	{ 0x43d, 0x380 },
	{ 0x43f, 0x800 },
	{ 0x440, 0x3f },
	{ 0x448, 0xfff },
	{ 0x490, 0x69 },
	{ 0x492, 0x69 },
	{ 0x4a0, 0x3210 },
	{ 0x4a1, 0x3200 },
	{ 0x4a2, 0x3200 },
	{ 0x4a8, 0x7020 },
	{ 0x4a9, 0x7020 },
	{ 0x4b6, 0x8080 },
	{ 0x500, 0x2b },
	{ 0x501, 0x1 },
	{ 0x502, 0x1 },
	{ 0x503, 0x0 },
	{ 0x504, 0x2 },
	{ 0x505, 0x20 },
	{ 0x506, 0x20 },
	{ 0x507, 0x1010 },
	{ 0x508, 0x1010 },
	{ 0x509, 0x0 },
	{ 0x50a, 0x1 },
	{ 0x50b, 0x2 },
	{ 0x50c, 0x3 },
	{ 0x50d, 0x4 },
	{ 0x50e, 0x5 },
	{ 0x50f, 0x6 },
	{ 0x510, 0x7 },
	{ 0x511, 0x0 },
	{ 0x512, 0x1 },
	{ 0x513, 0x2 },
	{ 0x514, 0x3 },
	{ 0x515, 0x4 },
	{ 0x516, 0x5 },
	{ 0x517, 0x6 },
	{ 0x518, 0x7 },
	{ 0x519, 0x0 },
	{ 0x51a, 0x3 },
	{ 0x540, 0xc },
	{ 0x545, 0x40 },
	{ 0x546, 0x40 },
	{ 0x547, 0x1818 },
	{ 0x548, 0x1818 },
	{ 0x54a, 0x1 },
	{ 0x54b, 0x2 },
	{ 0x54c, 0x3 },
	{ 0x54d, 0x4 },
	{ 0x54e, 0x5 },
	{ 0x54f, 0x6 },
	{ 0x550, 0x7 },
	{ 0x552, 0x1 },
	{ 0x553, 0x2 },
	{ 0x554, 0x3 },
	{ 0x555, 0x4 },
	{ 0x556, 0x5 },
	{ 0x557, 0x6 },
	{ 0x558, 0x7 },
	{ 0x580, 0xc },
	{ 0x585, 0x40 },
	{ 0x586, 0x40 },
	{ 0x587, 0x1818 },
	{ 0x588, 0x1818 },
	{ 0x58a, 0x1 },
	{ 0x592, 0x1 },
	{ 0x5a0, 0x2b },
	{ 0x5a1, 0x1 },
	{ 0x5a2, 0x1 },
	{ 0x5a3, 0x4800 },
	{ 0x5a4, 0x2 },
	{ 0x5a5, 0x20 },
	{ 0x5a6, 0x20 },
	{ 0x5a7, 0x1010 },
	{ 0x5a8, 0x1010 },
	{ 0x5a9, 0x0 },
	{ 0x5aa, 0x1 },
	{ 0x5b1, 0x0 },
	{ 0x5b2, 0x1 },
	{ 0x5b9, 0x3 },
	{ 0x5c4, 0x1 },
	{ 0x641, 0x80 },
	{ 0x643, 0x80 },
	{ 0x645, 0x80 },
	{ 0x647, 0x80 },
	{ 0x649, 0x80 },
	{ 0x64b, 0x80 },
	{ 0x64d, 0x80 },
	{ 0x64f, 0x80 },
	{ 0x681, 0x80 },
	{ 0x683, 0x80 },
	{ 0x685, 0x80 },
	{ 0x687, 0x80 },
	{ 0x689, 0x80 },
	{ 0x68b, 0x80 },
	{ 0x68d, 0x80 },
	{ 0x68f, 0x80 },
	{ 0x691, 0x80 },
	{ 0x693, 0x80 },
	{ 0x695, 0x80 },
	{ 0x697, 0x80 },
	{ 0x699, 0x80 },
	{ 0x69b, 0x80 },
	{ 0x69d, 0x80 },
	{ 0x69f, 0x80 },
	{ 0x6a1, 0x80 },
	{ 0x6a3, 0x80 },
	{ 0x6a5, 0x80 },
	{ 0x6a7, 0x80 },
	{ 0x6a9, 0x80 },
	{ 0x6ab, 0x80 },
	{ 0x6ad, 0x80 },
	{ 0x6af, 0x80 },
	{ 0x6b1, 0x80 },
	{ 0x6b3, 0x80 },
	{ 0x6b5, 0x80 },
	{ 0x6b7, 0x80 },
	{ 0x6b9, 0x80 },
	{ 0x6bb, 0x80 },
	{ 0x6bd, 0x80 },
	{ 0x6bf, 0x80 },
	{ 0x6c1, 0x80 },
	{ 0x6c3, 0x80 },
	{ 0x6c5, 0x80 },
	{ 0x6c7, 0x80 },
	{ 0x6c9, 0x80 },
	{ 0x6cb, 0x80 },
	{ 0x6cd, 0x80 },
	{ 0x6cf, 0x80 },
	{ 0x6d1, 0x80 },
	{ 0x6d3, 0x80 },
	{ 0x6d5, 0x80 },
	{ 0x6d7, 0x80 },
	{ 0x6d9, 0x80 },
	{ 0x6db, 0x80 },
	{ 0x6dd, 0x80 },
	{ 0x6df, 0x80 },
	{ 0x701, 0x80 },
	{ 0x703, 0x80 },
	{ 0x705, 0x80 },
	{ 0x707, 0x80 },
	{ 0x709, 0x80 },
	{ 0x70b, 0x80 },
	{ 0x70d, 0x80 },
	{ 0x70f, 0x80 },
	{ 0x711, 0x80 },
	{ 0x713, 0x80 },
	{ 0x715, 0x80 },
	{ 0x717, 0x80 },
	{ 0x719, 0x80 },
	{ 0x71b, 0x80 },
	{ 0x71d, 0x80 },
	{ 0x71f, 0x80 },
	{ 0x721, 0x80 },
	{ 0x723, 0x80 },
	{ 0x725, 0x80 },
	{ 0x727, 0x80 },
	{ 0x729, 0x80 },
	{ 0x72b, 0x80 },
	{ 0x72d, 0x80 },
	{ 0x72f, 0x80 },
	{ 0x731, 0x80 },
	{ 0x733, 0x80 },
	{ 0x735, 0x80 },
	{ 0x737, 0x80 },
	{ 0x739, 0x80 },
	{ 0x73b, 0x80 },
	{ 0x73d, 0x80 },
	{ 0x73f, 0x80 },
	{ 0x741, 0x80 },
	{ 0x743, 0x80 },
	{ 0x745, 0x80 },
	{ 0x747, 0x80 },
	{ 0x749, 0x80 },
	{ 0x74b, 0x80 },
	{ 0x74d, 0x80 },
	{ 0x74f, 0x80 },
	{ 0x751, 0x80 },
	{ 0x753, 0x80 },
	{ 0x755, 0x80 },
	{ 0x757, 0x80 },
	{ 0x759, 0x80 },
	{ 0x75b, 0x80 },
	{ 0x75d, 0x80 },
	{ 0x75f, 0x80 },
	{ 0x761, 0x80 },
	{ 0x763, 0x80 },
	{ 0x765, 0x80 },
	{ 0x767, 0x80 },
	{ 0x769, 0x80 },
	{ 0x76b, 0x80 },
	{ 0x76d, 0x80 },
	{ 0x76f, 0x80 },
	{ 0x781, 0x80 },
	{ 0x783, 0x80 },
	{ 0x785, 0x80 },
	{ 0x787, 0x80 },
	{ 0x789, 0x80 },
	{ 0x78b, 0x80 },
	{ 0x78d, 0x80 },
	{ 0x78f, 0x80 },
	{ 0x7a0, 0x20 },
	{ 0x7a1, 0x88 },
	{ 0x7a2, 0x0 },
	{ 0x7a3, 0x80 },
	{ 0x7a4, 0x0 },
	{ 0x7a5, 0x80 },
	{ 0x7a6, 0x0 },
	{ 0x7a7, 0x80 },
	{ 0x7a8, 0x21 },
	{ 0x7a9, 0x88 },
	{ 0x7aa, 0x0 },
	{ 0x7ab, 0x80 },
	{ 0x7ac, 0x0 },
	{ 0x7ad, 0x80 },
	{ 0x7ae, 0x0 },
	{ 0x7af, 0x80 },
	{ 0x7c1, 0x80 },
	{ 0x7c3, 0x80 },
	{ 0x7c5, 0x80 },
	{ 0x7c7, 0x80 },
	{ 0x7c9, 0x80 },
	{ 0x7cb, 0x80 },
	{ 0x7cd, 0x80 },
	{ 0x7cf, 0x80 },
	{ 0x7d1, 0x80 },
	{ 0x7d3, 0x80 },
	{ 0x7d5, 0x80 },
	{ 0x7d7, 0x80 },
	{ 0x7d9, 0x80 },
	{ 0x7db, 0x80 },
	{ 0x7dd, 0x80 },
	{ 0x7df, 0x80 },
	{ 0x7e1, 0x80 },
	{ 0x7e3, 0x80 },
	{ 0x7e5, 0x80 },
	{ 0x7e7, 0x80 },
	{ 0x7e9, 0x80 },
	{ 0x7eb, 0x80 },
	{ 0x7ed, 0x80 },
	{ 0x7ef, 0x80 },
	{ 0x7f1, 0x80 },
	{ 0x7f3, 0x80 },
	{ 0x7f5, 0x80 },
	{ 0x7f7, 0x80 },
	{ 0x7f9, 0x80 },
	{ 0x7fb, 0x80 },
	{ 0x7fd, 0x80 },
	{ 0x7ff, 0x80 },
	{ 0x1700, 0x2001 },
	{ 0x1701, 0xe000 },
	{ 0x1702, 0x2001 },
	{ 0x1703, 0xe000 },
	{ 0x1704, 0x2001 },
	{ 0x1705, 0xe000 },
	{ 0x1706, 0x2001 },
	{ 0x1707, 0xe000 },
	{ 0x1708, 0x2001 },
	{ 0x1709, 0xe000 },
	{ 0x170a, 0x2001 },
	{ 0x170b, 0xe000 },
	{ 0x170c, 0x2001 },
	{ 0x170d, 0xe000 },
	{ 0x170e, 0x2001 },
	{ 0x170f, 0xe000 },
	{ 0x1710, 0x2001 },
	{ 0x1711, 0xe000 },
	{ 0x1712, 0x2001 },
	{ 0x1713, 0xe000 },
	{ 0x1714, 0x2001 },
	{ 0x1715, 0xe000 },
	{ 0x1716, 0x2001 },
	{ 0x1717, 0xe000 },
	{ 0x1718, 0x2001 },
	{ 0x1719, 0xe000 },
	{ 0x171a, 0x2001 },
	{ 0x171b, 0xe000 },
	{ 0x171c, 0x2000 },
	{ 0x171d, 0x6000 },
	{ 0x171e, 0x2000 },
	{ 0x171f, 0x6000 },
	{ 0x1720, 0x2000 },
	{ 0x1721, 0x6000 },
	{ 0x1722, 0x2000 },
	{ 0x1723, 0x6000 },
	{ 0x1724, 0x2000 },
	{ 0x1725, 0x6000 },
	{ 0x1726, 0x2000 },
	{ 0x1727, 0x6000 },
	{ 0x1728, 0x2000 },
	{ 0x1729, 0x6000 },
	{ 0x172a, 0x2000 },
	{ 0x172b, 0x6000 },
	{ 0x172c, 0x2000 },
	{ 0x172d, 0x6000 },
	{ 0x172e, 0x2000 },
	{ 0x172f, 0x6000 },
	{ 0x1730, 0x2000 },
	{ 0x1731, 0x6000 },
	{ 0x1732, 0x2000 },
	{ 0x1733, 0x6000 },
	{ 0x1734, 0x2000 },
	{ 0x1735, 0x6000 },
	{ 0x1736, 0x2000 },
	{ 0x1737, 0x6000 },
	{ 0x1738, 0x2000 },
	{ 0x1739, 0x6000 },
	{ 0x173a, 0x2000 },
	{ 0x173b, 0x6000 },
	{ 0x173c, 0x2000 },
	{ 0x173d, 0xe000 },
	{ 0x173e, 0x2000 },
	{ 0x173f, 0xe000 },
	{ 0x1740, 0x2001 },
	{ 0x1741, 0xe000 },
	{ 0x1742, 0x2001 },
	{ 0x1743, 0xe000 },
	{ 0x1744, 0x2001 },
	{ 0x1745, 0xe000 },
	{ 0x1746, 0x2001 },
	{ 0x1747, 0xe000 },
	{ 0x1748, 0x2001 },
	{ 0x1749, 0xe000 },
	{ 0x174a, 0x2001 },
	{ 0x174b, 0xe000 },
	{ 0x174c, 0x2001 },
	{ 0x174d, 0xe000 },
	{ 0x174e, 0x2001 },
	{ 0x174f, 0xe000 },
};

static const uint8_t ha_amp_table[][2] = {
	{ 0x11, 0xc0 },
	{ 0x12, 0x0 },
	{ 0x13, 0x0 },
	{ 0x14, 0xf0 },
	{ 0x15, 0x0 },
	{ 0x16, 0xab },
	{ 0x17, 0x89 },
	{ 0x18, 0x0 },
	{ 0x19, 0x0 },
	{ 0x1a, 0x46 },
	{ 0x1b, 0x80 },
	{ 0x1c, 0x0 },
	{ 0x1d, 0x40 },
	{ 0x1e, 0x0 },
	{ 0x1f, 0x1 },
	{ 0x20, 0x42 },
	{ 0x21, 0xc8 },
	{ 0x22, 0x22 },
	{ 0x23, 0x20 },
	{ 0x24, 0x0 },
	{ 0x25, 0x0 },
	{ 0x26, 0x0 },
	{ 0x27, 0xff },
	{ 0x28, 0xff },
	{ 0x29, 0xff },
	{ 0x2a, 0xf0 },
	{ 0x2b, 0x2 },
	{ 0x2c, 0xd9 },
	{ 0x2d, 0x74 },
	{ 0x2e, 0x2 },
	{ 0x2f, 0x0 },
	{ 0x30, 0xa },
	{ 0x31, 0x0 },
	{ 0x32, 0x80 },
	{ 0x34, 0x12 },
	{ 0x35, 0x1 },
	{ 0x36, 0x93 },
	{ 0x37, 0x0 },
};
'''


NOBLELTE_AUDIO_BLOCK = r'''/*
 * NOBLELTE (Galaxy Note 5 SM-N920L, Exynos 7420) speaker audio:
 *   - Codec:     WM1840 (Clearwater, ID 0x6338) on SPI0 (0x14d20000), pins GPD8-0 (CLK),
 *                GPD6-0/1 (MISO/MOSI) func 2, GPD8-1 (CS GPIO) on pinctrl@13470000;
 *                reset GPF4-0 and clk_sel GPF5-6 (LOW = AP MCLK1 24 MHz) on pinctrl@14870000;
 *                supplies S2MPS15 LDO16 (1.8V) & LDO26 (1.2V).
 *   - Amp:       MAX98505 (rev 0x8b) @ 0x31 on HSI2C_0 (0x13640000, pins GPD2-0/1 func 2).
 *   - I2S0:      Exynos 7420 LPASS (0x11400000), CMU_AUD (0x114c0000), I2S0 (0x11440000),
 *                pins GPZ0-0..6 (0x114b0000), PMU AUD (0x105c4000), MCLK1 (0x105c0a00 = 0x1000).
 *   - Boot-args: heroaudio=0 off (default), 1 SPI+AMP probe, 2 3-second 440 Hz tone,
 *                3 /dev/hakios-audio + 0.5 s startup chime (48 kHz stereo 16-bit, 24 MHz timer).
 */
#include <miscfs/devfs/devfs.h>
#include <sys/conf.h>
#include <sys/errno.h>
#include <sys/ioccom.h>
#include <sys/proc.h>
#include <sys/uio.h>
#include "herolte_audio_table.h"

extern bool noblelte_s2mps15_enable_codec_rails(void);
extern bool noblelte_amp_i2c_read(uint8_t reg, uint8_t *out);
extern bool noblelte_amp_i2c_write(uint8_t reg, uint8_t val);

#define HA_SPI_PA       0x14d20000u
#define HA_PERIC1_PA    0x14c80000u
#define HA_BUS0_PA      0x13470000u
#define HA_ALIVE2_PA    0x14870000u
#define HA_GPD6         0x140u
#define HA_GPD8         0x180u
#define HA_GPF4         0x0a0u
#define HA_GPF5         0x0c0u
#define HA_TIMER_HZ     24000000u

static vm_offset_t ha_spi, ha_bus0;

static bool
ha_byte(uint8_t out, uint8_t *in)
{
	hg_wr(ha_spi, 0x18, out);
	for (unsigned i = 0; i < 20000; i++) {
		if ((hg_rd(ha_spi, 0x14) >> 15) & 0x1ff) {
			*in = (uint8_t)hg_rd(ha_spi, 0x1c);
			return true;
		}
		delay(1);
	}
	return false;
}

static bool
ha_read(uint32_t reg, uint16_t *value)
{
	uint32_t address = reg | 0x80000000u;
	uint8_t bytes[8] = { (uint8_t)(address >> 24), (uint8_t)(address >> 16), (uint8_t)(address >> 8), (uint8_t)address };
	uint8_t got[8] = { 0 };
	uint32_t dat = hg_rd(ha_bus0, HA_GPD8 + 4);
	hg_wr(ha_bus0, HA_GPD8 + 4, dat & ~(1u << 1));
	delay(2);
	bool ok = true;
	for (unsigned i = 0; ok && i < 8; i++) {
		ok = ha_byte(bytes[i], &got[i]);
	}
	delay(2);
	hg_wr(ha_bus0, HA_GPD8 + 4, dat | (1u << 1));
	*value = (uint16_t)((got[6] << 8) | got[7]);
	return ok;
}

static void
ha_write(uint32_t reg, uint16_t value)
{
	uint8_t bytes[8] = { (uint8_t)(reg >> 24), (uint8_t)(reg >> 16), (uint8_t)(reg >> 8), (uint8_t)reg, 0, 0,
		(uint8_t)(value >> 8), (uint8_t)value };
	uint8_t got;
	uint32_t dat = hg_rd(ha_bus0, HA_GPD8 + 4);
	hg_wr(ha_bus0, HA_GPD8 + 4, dat & ~(1u << 1));
	delay(2);
	for (unsigned i = 0; i < 8; i++) {
		if (!ha_byte(bytes[i], &got)) {
			break;
		}
	}
	delay(2);
	hg_wr(ha_bus0, HA_GPD8 + 4, dat | (1u << 1));
}

static void
ha_codec_setup(void)
{
	unsigned written = 0;
	/* Phase 0: power & GPIO muxes; Phase 1: FLL1/2/AO params + enable; Phase 2: clocks; Phase 3: AIF1/AIF4/mixers. */
	for (unsigned phase = 0; phase < 4; phase++) {
		for (unsigned i = 0; i < sizeof(ha_codec_table) / sizeof(ha_codec_table[0]); i++) {
			uint16_t reg = ha_codec_table[i][0], value = ha_codec_table[i][1], now = 0;
			bool p0 = (reg < 0x100u) || (reg >= 0x1700u && reg < 0x1750u);
			bool p1 = (reg >= 0x172u && reg <= 0x1ddu);
			bool p2 = (reg >= 0x100u && reg < 0x172u);
			bool p3 = (reg >= 0x200u && reg < 0x1700u);
			if ((phase == 0 && !p0) || (phase == 1 && !p1) || (phase == 2 && !p2) || (phase == 3 && !p3)) {
				continue;
			}
			if (ha_read(reg, &now) && now != value) {
				ha_write(reg, value);
				written++;
			}
		}
		if (phase == 1) {
			ha_write(0x171u, 1u);   /* FLL1 enable */
			ha_write(0x191u, 1u);   /* FLL2 enable */
			ha_write(0x1b1u, 1u);   /* FLLAO enable */
			hg_msleep(25);
		}
	}
	hg_msleep(20);
	uint16_t s0 = 0, s1 = 0, s2 = 0, s3 = 0, s4 = 0;
	ha_read(0x101u, &s0);
	ha_read(0x171u, &s1);
	ha_read(0x1881u, &s2);
	ha_read(0x51au, &s3);
	ha_read(0x5b9u, &s4);
	printf("NOBLELTE AUDIO: WM1840 %u regs written; sysclk=%#x fll1=%#x lock=%#x aif1=%#x aif4=%#x\n",
	    written, s0, s1, s2, s3, s4);
}

#define HA_RING_FRAMES  32768u
#define HA_RATE         48000u
#define HA_FIFO_BURST   32u
static uint32_t ha_ring[HA_RING_FRAMES];
static volatile uint32_t ha_ring_in, ha_ring_out;
static uint64_t ha_ring_lost, ha_ring_short;
static vm_offset_t ha_i2s;
static bool ha_serve;

static int
ha_dev_open(__unused dev_t dev, __unused int flags, __unused int devtype, __unused struct proc *p)
{
	char name[32];
	proc_selfname(name, sizeof(name));
	printf("NOBLELTE AUDIO: /dev/hakios-audio opened by %s\n", name);
	return 0;
}

static int
ha_dev_close(__unused dev_t dev, __unused int flags, __unused int devtype, __unused struct proc *p)
{
	return 0;
}

static int
ha_dev_write(__unused dev_t dev, struct uio *uio, __unused int ioflag)
{
	uint32_t frames[256];
	int error = 0;
	while (uio_resid(uio) >= 4) {
		user_ssize_t bytes = uio_resid(uio);
		bytes = bytes > (user_ssize_t)sizeof(frames) ? (user_ssize_t)sizeof(frames) : bytes & ~(user_ssize_t)3;
		error = uiomove((caddr_t)frames, (int)bytes, uio);
		if (error) {
			break;
		}
		for (unsigned i = 0; i < (unsigned)(bytes / 4); i++) {
			if (ha_ring_in - ha_ring_out >= HA_RING_FRAMES) {
				ha_ring_lost++;
				continue;
			}
			ha_ring[ha_ring_in % HA_RING_FRAMES] = frames[i];
			__asm__ volatile ("dmb ish" ::: "memory");
			ha_ring_in++;
		}
	}
	return error;
}

static int
ha_dev_ioctl(__unused dev_t dev, u_long command, caddr_t data, __unused int flags, __unused struct proc *p)
{
	if (command == _IOW('r', 2, char[200])) {
		data[199] = '\0';
		printf("NOBLELTE AUDIO: plug-in: %s", data);
	}
	return 0;
}

static const struct cdevsw ha_cdevsw = {
	.d_open = ha_dev_open, .d_close = ha_dev_close, .d_read = eno_rdwrt, .d_write = ha_dev_write,
	.d_ioctl = ha_dev_ioctl, .d_stop = eno_stop, .d_reset = eno_reset, .d_select = eno_select,
	.d_mmap = eno_mmap, .d_strategy = eno_strat, .d_type = 0
};

static void
ha_feed_thread(__unused void *arg, __unused wait_result_t wr)
{
	static int sleep_on;
	uint64_t last = mach_absolute_time(), told = last, played = 0;
	for (;;) {
		uint64_t now = mach_absolute_time();
		uint32_t due = (uint32_t)((now - last) * HA_RATE / HA_TIMER_HZ);
		last += (uint64_t)due * HA_TIMER_HZ / HA_RATE;
		due = due > HA_FIFO_BURST ? HA_FIFO_BURST : due;
		uint32_t in = ha_ring_in, out = ha_ring_out;
		ha_ring_short += (in != out && in - out < due) ? 1 : 0;
		while (due-- && in != out) {
			hg_wr(ha_i2s, 0x10, ha_ring[out % HA_RING_FRAMES]);
			out++;
			played++;
		}
		ha_ring_out = out;
		if (now - told > (uint64_t)HA_TIMER_HZ * 10u && played != 0) {
			printf("NOBLELTE AUDIO: %llu frames played, %llu lost, %llu short; i2s con=%#x fic=%#x\n",
			    played, ha_ring_lost, ha_ring_short, hg_rd(ha_i2s, 0), hg_rd(ha_i2s, 8));
			told = now;
			played = 0;
		}
		uint64_t deadline;
		clock_interval_to_deadline(in == out ? 2000 : 300, NSEC_PER_USEC, &deadline);
		(void)assert_wait_deadline(&sleep_on, THREAD_UNINT, deadline);
		(void)thread_block(THREAD_CONTINUE_NULL);
	}
}

static void
ha_dev_make(void)
{
	int major = cdevsw_add(-1, &ha_cdevsw);
	if (major < 0 || devfs_make_node(makedev(major, 0), DEVFS_CHAR, UID_ROOT, GID_WHEEL, 0666, "hakios-audio") == NULL) {
		printf("NOBLELTE AUDIO: failed to create /dev/hakios-audio\n");
	} else {
		printf("NOBLELTE AUDIO: /dev/hakios-audio created\n");
	}
}

static void
ha_serve_start(vm_offset_t i2s)
{
	extern kern_return_t kernel_thread_start_priority(thread_continue_t, void *, integer_t, thread_t *);
	thread_t thread;
	ha_i2s = i2s;
	/* Short 0.35s 440 Hz chime through the ring to verify speaker output at boot. */
	int32_t a = 0, b = 2621;
	for (unsigned i = 0; i < (HA_RATE * 7u) / 20u; i++) {
		uint16_t sample = (uint16_t)(int16_t)a;
		ha_ring[ha_ring_in % HA_RING_FRAMES] = ((uint32_t)sample << 16) | sample;
		ha_ring_in++;
		a += (b * 1887) >> 15;
		b -= (a * 1887) >> 15;
	}
	if (kernel_thread_start_priority(ha_feed_thread, NULL, 90, &thread) == KERN_SUCCESS) {
		thread_deallocate(thread);
	}
	printf("NOBLELTE AUDIO: /dev/hakios-audio playing\n");
}

static void
ha_tone(vm_offset_t pmu)
{
	vm_offset_t aud = ml_io_map(0x114c0000u, 0x1000);
	vm_offset_t lpass = ml_io_map(0x11400000u, 0x1000);
	vm_offset_t i2s = ml_io_map(0x11440000u, 0x1000);
	vm_offset_t pins = ml_io_map(0x114b0000u, 0x1000);
	if (!aud || !lpass || !i2s || !pins) {
		printf("NOBLELTE AUDIO: AUD MMIO mapping failed\n");
		return;
	}
	/* Exynos 7420 AUD power domain (0x105c4000) & PAD_RETENTION_AUD_OPTION (0x105c3028 bit 28). */
	printf("NOBLELTE AUDIO: PMU debug=%#x aud_cfg=%#x aud_stat=%#x\n",
	    hg_rd(pmu, 0x0a00), hg_rd(pmu, 0x4000), hg_rd(pmu, 0x4004));
	hg_wr(pmu, 0x4000, 0xfu);
	for (unsigned i = 0; i < 1000 && (hg_rd(pmu, 0x4004) & 0xfu) != 0xfu; i++) {
		delay(10);
	}
	hg_wr(pmu, 0x3028, 1u << 28);
	printf("NOBLELTE AUDIO: AUD stat=%#x; cmu_aud mux=%#x aclk=%#x pclk=%#x sclk=%#x\n",
	    hg_rd(pmu, 0x4004), hg_rd(aud, 0x200), hg_rd(aud, 0x800), hg_rd(aud, 0x900), hg_rd(aud, 0xa00));
	/* Exynos 7420 CMU_AUD: ungate ACLK/PCLK/SCLK (same as Linux lpass_reset_clk_default). */
	hg_wr(aud, 0x800, 0xffffffffu);
	hg_wr(aud, 0x900, 0xffffffffu);
	hg_wr(aud, 0xa00, 0xffffffffu);
	hg_wr(lpass, 0x08, hg_rd(lpass, 0x08) | (1u << 8) | (1u << 1) | (1u << 0));
	hg_wr(pins, 0x00, 0x2222222u);
	printf("NOBLELTE AUDIO: lpass ver=%#x rst=%#x; i2s con=%#x mod=%#x ver=%#x\n",
	    hg_rd(lpass, 0), hg_rd(lpass, 0x08), hg_rd(i2s, 0), hg_rd(i2s, 4), hg_rd(i2s, 0x44));

	ha_codec_setup();

	/* Configure MAX98505 smart amp @ 0x31 on HSI2C_0. */
	uint8_t rev = 0;
	bool rev_ok = noblelte_amp_i2c_read(0xffu, &rev);
	printf("NOBLELTE AUDIO: MAX98505 rev=%#x (%s)\n", rev, rev_ok ? "ok" : "NO ACK");
	bool ok = rev_ok;
	for (unsigned i = 0; ok && i < sizeof(ha_amp_table) / sizeof(ha_amp_table[0]); i++) {
		ok = noblelte_amp_i2c_write(ha_amp_table[i][0], ha_amp_table[i][1]) && ok;
	}
	if (ok) {
		ok = noblelte_amp_i2c_write(0x38u, 0x80u) && noblelte_amp_i2c_write(0x3au, 0xf8u);
	}
	printf("NOBLELTE AUDIO: MAX98505 speaker amp %s\n", ok ? "ENABLED" : "FAILED");

	/* Exynos 7420 I2S0: CON_RSTCLR, TXFLUSH, OPCLK=PCLK + CDCLK in + slave to WM1840 AIF1, 16-bit TX. */
	hg_wr(i2s, 0x00, 1u << 31);
	hg_wr(i2s, 0x08, 1u << 15);
	delay(10);
	hg_wr(i2s, 0x08, 0);
	hg_wr(i2s, 0x04, (3u << 30) | (1u << 22));
	hg_wr(i2s, 0x04, (3u << 30) | (1u << 22) | (1u << 12));
	hg_wr(i2s, 0x00, (1u << 31) | 1u);
	printf("NOBLELTE AUDIO: i2s0 active con=%#x mod=%#x fic=%#x\n", hg_rd(i2s, 0), hg_rd(i2s, 4), hg_rd(i2s, 8));

	if (ha_serve) {
		ha_serve_start(i2s);
		return;
	}

	/* heroaudio=2: 3-second 440 Hz test sine wave. */
	uint64_t tone_start = mach_absolute_time();
	static int16_t wave[109];
	int32_t a = 0, b = 3276;
	for (unsigned i = 0; i < 109; i++) {
		wave[i] = (int16_t)a;
		a += (b * 1887) >> 15;
		b -= (a * 1887) >> 15;
	}
	unsigned sent = 0, stuck = 0, phase = 0;
	while (sent < HA_RATE * 3u) {
		if (hg_rd(i2s, 0) & (1u << 8)) {
			delay(20);
			if (++stuck > 50000) {
				break;
			}
			continue;
		}
		uint16_t sample = (uint16_t)wave[phase];
		hg_wr(i2s, 0x10, ((uint32_t)sample << 16) | sample);
		phase = (phase + 1) % 109;
		sent++;
	}
	printf("NOBLELTE AUDIO: tone %u frames in %llu ms, waits=%u, i2s con=%#x fic=%#x\n",
	    sent, (mach_absolute_time() - tone_start) / (HA_TIMER_HZ / 1000u), stuck, hg_rd(i2s, 0), hg_rd(i2s, 8));
	hg_wr(i2s, 0x00, 1u << 31);
}

static void
hg_audio_thread(void *arg, __unused wait_result_t wr)
{
	int mode = (int)(uintptr_t)arg;
	if (mode == 3) {
		ha_dev_make();
	}
	hg_msleep(12000);

	vm_offset_t pmu = ml_io_map(0x105c0000u, 0x5000);
	vm_offset_t peric1 = ml_io_map(HA_PERIC1_PA, 0x1000);
	vm_offset_t alive2 = ml_io_map(HA_ALIVE2_PA, 0x1000);
	ha_bus0 = ml_io_map(HA_BUS0_PA, 0x1000);
	ha_spi = ml_io_map(HA_SPI_PA, 0x1000);
	if (!pmu || !peric1 || !alive2 || !ha_bus0 || !ha_spi) {
		printf("NOBLELTE AUDIO: MMIO mapping failed\n");
		return;
	}

	/* 1. Power WM1840 rails (S2MPS15 LDO16 1.8V + LDO26 1.2V). */
	(void)noblelte_s2mps15_enable_codec_rails();

	/* 2. Enable AP MCLK1 (24 MHz XXTI via PMU_DEBUG = 0x1000, bit 0 = 0 enabled) & audio_clk_sel GPF5-6 = 0. */
	hg_wr(alive2, HA_GPF5 + 4, hg_rd(alive2, HA_GPF5 + 4) & ~(1u << 6));
	hg_wr(alive2, HA_GPF5, (hg_rd(alive2, HA_GPF5) & ~(0xfu << 24)) | (1u << 24));
	uint32_t pdbg = hg_rd(pmu, 0x0a00);
	hg_wr(pmu, 0x0a00, (pdbg & ~((0x1fu << 8) | 1u)) | (0x10u << 8));
	printf("NOBLELTE AUDIO: MCLK1 PMU_DEBUG %#x -> %#x\n", pdbg, hg_rd(pmu, 0x0a00));

	/* 3. Unmask SPI0 clocks in Exynos 7420 CMU_PERIC1: mux=fin_pll (24 MHz), PCLK_SPI0 & SCLK_SPI0 bit 12. */
	hg_wr(peric1, 0x0204, hg_rd(peric1, 0x0204) & ~1u);
	hg_wr(peric1, 0x0900, hg_rd(peric1, 0x0900) | (1u << 12));
	hg_wr(peric1, 0x0a00, hg_rd(peric1, 0x0a00) | (1u << 12));
	hg_msleep(2);

	/* 4. Configure SPI0 pins (GPD8-0 CLK func 2, GPD8-1 CS output HIGH; GPD6-0/1 MISO/MOSI func 2) & reset WM1840 (GPF4-0). */
	hg_wr(ha_bus0, HA_GPD8 + 4, hg_rd(ha_bus0, HA_GPD8 + 4) | (1u << 1));
	hg_wr(ha_bus0, HA_GPD8, (hg_rd(ha_bus0, HA_GPD8) & ~0xffu) | 0x12u);
	hg_wr(ha_bus0, HA_GPD6, (hg_rd(ha_bus0, HA_GPD6) & ~0xffu) | 0x22u);

	hg_wr(alive2, HA_GPF4, (hg_rd(alive2, HA_GPF4) & ~0xfu) | 1u);
	hg_wr(alive2, HA_GPF4 + 4, hg_rd(alive2, HA_GPF4 + 4) & ~1u);
	hg_msleep(5);
	hg_wr(alive2, HA_GPF4 + 4, hg_rd(alive2, HA_GPF4 + 4) | 1u);
	hg_msleep(15);

	/* 5. Initialize Exynos 7420 SPI0 (mode 0, 8-bit, 24 MHz / 4 = 6 MHz, manual CS). */
	hg_wr(ha_spi, 0x00, 1u << 5);
	delay(10);
	hg_wr(ha_spi, 0x00, 0);
	hg_wr(ha_spi, 0x04, (1u << 8) | 1u);
	hg_wr(ha_spi, 0x08, 0);
	hg_wr(ha_spi, 0x0c, 0);
	hg_wr(ha_spi, 0x10, 0);
	hg_wr(ha_spi, 0x00, 3u);

	uint16_t id0 = 0, id1 = 0;
	bool ok0 = ha_read(0x0000u, &id0);
	bool ok1 = ha_read(0x0001u, &id1);
	printf("NOBLELTE AUDIO: WM1840 id0=%#x(%s) id1=%#x(%s) spi_stat=%#x\n",
	    id0, ok0 ? "ok" : "TIMEOUT", id1, ok1 ? "ok" : "TIMEOUT", hg_rd(ha_spi, 0x14));
	if (!ok0 || id0 != 0x6338u) {
		printf("NOBLELTE AUDIO: unexpected WM1840 ID (expect 0x6338); stopping\n");
		return;
	}
	if (mode == 1) {
		uint8_t rev = 0;
		bool rok = noblelte_amp_i2c_read(0xffu, &rev);
		printf("NOBLELTE AUDIO: probe MAX98505 rev=%#x (%s)\n", rev, rok ? "ok" : "NO ACK");
		return;
	}
	ha_serve = (mode == 3);
	ha_tone(pmu);
}

'''

def patch_xnu(xnu_dir: Path) -> None:
    print(f"Applying NOBLELTE (Exynos 7420 / SM-N920L) adaptations to {xnu_dir}...")

    # 1. Exynos 7420 Physical Timer (CNTPCT_EL0 / CNTP_TVAL_EL0 / CNTP_CTL_EL0 / PPI 14 = INTID 30):
    #    Exynos 7420 PSCI leaves CNTVOFF_EL2 uninitialized on secondary CPUs (hence Linux exynos7420.dtsi
    #    sets 'use-physical-timer'), which caused recount.c:964 bit-63 panic on CPU 1. Switching to the
    #    hardware-shared physical counter + PPI 14 (INTID 30) gives clean 4-core/8-core SMP!
    replace_exact(
        xnu_dir / "pexpert/pexpert/arm64/A5XELTE.h",
        "#define A5XELTE_VTIMER_INTID         27",
        "#define A5XELTE_VTIMER_INTID         30  /* Note 5 Exynos 7420: Non-Secure Physical Timer PPI 14 */",
        "A5XELTE.h physical timer INTID 30",
    )
    fiq_path = xnu_dir / "pexpert/arm/pe_fiq.c"
    fiq_text = fiq_path.read_text(encoding="utf-8")
    assert fiq_text.count("(1U << 27) | (1U << 1)") == 2, f"pe_fiq.c expected 2 timer bitmasks, got {fiq_text.count('(1U << 27) | (1U << 1)')}"
    fiq_path.write_text(fiq_text.replace("(1U << 27) | (1U << 1)", "(1U << 30) | (1U << 1)"), encoding="utf-8")
    print("OK [pe_fiq.c GICv2 PPI 14 INTID 30] -> pe_fiq.c")

    mr_path = xnu_dir / "osfmk/arm64/machine_routines.c"
    for old_s, new_s, lbl in [
        (
            "\treturn USER_TIMEBASE_SPEC;",
            "\treturn USER_TIMEBASE_NONE; /* Note 5: EL0 uses physical counter via kernel/trap */",
            "machine_routines.c USER_TIMEBASE_NONE",
        ),
        (
            '\t\t__builtin_arm_wsr64("CNTV_TVAL_EL0", (uint64_t)dec_value);',
            '\t\t__builtin_arm_wsr64("CNTP_TVAL_EL0", (uint64_t)dec_value);',
            "machine_routines.c ml_set_decrementer CNTP",
        ),
        (
            '\treturn __builtin_arm_rsr64("CNTVCT_EL0");',
            '\treturn __builtin_arm_rsr64("CNTPCT_EL0");',
            "machine_routines.c nonspeculative_timebase CNTPCT",
        ),
        (
            '\t\tclock = __builtin_arm_rsr64("CNTVCT_EL0");',
            '\t\tclock = __builtin_arm_rsr64("CNTPCT_EL0");',
            "machine_routines.c ml_get_speculative_timebase CNTPCT",
        ),
        (
            '\t\twide_val = __builtin_arm_rsr64("CNTV_TVAL_EL0");',
            '\t\twide_val = __builtin_arm_rsr64("CNTP_TVAL_EL0");',
            "machine_routines.c ml_get_decrementer CNTP",
        ),
        (
            '\tuint64_t cntv_ctl = __builtin_arm_rsr64("CNTV_CTL_EL0");',
            '\tuint64_t cntv_ctl = __builtin_arm_rsr64("CNTP_CTL_EL0");',
            "machine_routines.c ml_get_timer_pending CNTP",
        ),
        (
            '\tuint64_t cntvctl = CNTV_CTL_EL0_ENABLE; /* One wants to use 32 bits, but "mrs" prefers it this way */\n\n'
            '\t__builtin_arm_wsr64("CNTV_CTL_EL0", cntvctl);\n'
            '\t/* disable the physical timer as a precaution, as its registers reset to architecturally unknown values */\n'
            '\t__builtin_arm_wsr64("CNTP_CTL_EL0", CNTP_CTL_EL0_IMASKED);',
            '\tuint64_t cntpctl = CNTP_CTL_EL0_ENABLE;\n\n'
            '\t__builtin_arm_wsr64("CNTP_CTL_EL0", cntpctl);\n'
            '\t/* Note 5 Exynos 7420: use physical timer, mask virtual timer */\n'
            '\t__builtin_arm_wsr64("CNTV_CTL_EL0", CNTV_CTL_EL0_IMASKED);',
            "machine_routines.c enable physical timer",
        ),
    ]:
        replace_exact(mr_path, old_s, new_s, lbl)

    # Route any direct EL0 MRS CNTVCT_EL0/CNTPCT_EL0 traps cleanly to CNTPCT_EL0 via v80emu
    replace_exact(
        xnu_dir / "osfmk/arm64/sleh.c",
        '\tif (PSR64_IS_KERNEL(get_saved_state_cpsr(state))) {\n'
        '\t\tpanic("MSR/MRS trap (ESR 0x%x) from kernel", esr);\n'
        '\t}\n\n'
        '\tCOPYIN(get_saved_state_pc(state), (char *)&instr, sizeof(instr));\n'
        '\tcodes[1] = instr;',
        '\tif (PSR64_IS_KERNEL(get_saved_state_cpsr(state))) {\n'
        '\t\tpanic("MSR/MRS trap (ESR 0x%x) from kernel", esr);\n'
        '\t}\n\n'
        '\tCOPYIN(get_saved_state_pc(state), (char *)&instr, sizeof(instr));\n'
        '#if HEROLTE_V80EMU\n'
        '\tif (herolte_v80emu_handle(state, instr)) {\n'
        '\t\treturn;\n'
        '\t}\n'
        '#endif\n'
        '\tcodes[1] = instr;',
        "sleh.c handle_msr_trap v80emu",
    )
    replace_exact(
        xnu_dir / "osfmk/arm64/herolte_v80emu_core.h",
        "#define V80EMU_SR_CNTPCTSS      V80EMU_SYSREG(3, 3, 14, 0, 5)\n"
        "#define V80EMU_SR_CNTVCTSS      V80EMU_SYSREG(3, 3, 14, 0, 6)",
        "#define V80EMU_SR_CNTPCT        V80EMU_SYSREG(3, 3, 14, 0, 1)\n"
        "#define V80EMU_SR_CNTVCT        V80EMU_SYSREG(3, 3, 14, 0, 2)\n"
        "#define V80EMU_SR_CNTPCTSS      V80EMU_SYSREG(3, 3, 14, 0, 5)\n"
        "#define V80EMU_SR_CNTVCTSS      V80EMU_SYSREG(3, 3, 14, 0, 6)",
        "herolte_v80emu_core.h CNTVCT/CNTPCT defs",
    )
    replace_exact(
        xnu_dir / "osfmk/arm64/herolte_v80emu_core.h",
        "\t\tif (sr == V80EMU_SR_CNTVCTSS || sr == V80EMU_SR_CNTPCTSS) {",
        "\t\tif (sr == V80EMU_SR_CNTVCTSS || sr == V80EMU_SR_CNTPCTSS || sr == V80EMU_SR_CNTVCT || sr == V80EMU_SR_CNTPCT) {",
        "herolte_v80emu_core.h handle CNTVCT/CNTPCT",
    )
    replace_exact(
        xnu_dir / "osfmk/arm64/herolte_v80emu.c",
        '\treturn physical ? __builtin_arm_rsr64("CNTPCT_EL0") : __builtin_arm_rsr64("CNTVCT_EL0");',
        '\t(void)physical;\n\treturn __builtin_arm_rsr64("CNTPCT_EL0");',
        "herolte_v80emu.c always read CNTPCT_EL0",
    )

    # 2. a5xelte_keys.c: Note 5 GPIO buttons (Power GPA2-2, Vol+ GPA0-2, Vol- GPA0-3, Home GPA0-5)
    #    + track noblelte_last_input_at for 15s auto-lock + Vol Up & Vol Down simultaneous torch toggle.
    keys_path = xnu_dir / "bsd/dev/a5xelte_keys.c"
    replace_exact(
        keys_path,
        "static const uint8_t a5_key_pins[4] = {8 + 4, 3, 4, 5};",
        "static const uint8_t a5_key_pins[4] = {8 + 2, 2, 3, 5}; /* Note 5 */",
        "a5xelte_keys.c Note 5 pins",
    )
    replace_exact(
        keys_path,
        "extern uint64_t a5xelte_power_pressed_at;\n"
        "uint64_t a5xelte_power_pressed_at;",
        "extern uint64_t a5xelte_power_pressed_at;\n"
        "uint64_t a5xelte_power_pressed_at;\n"
        "extern volatile uint64_t noblelte_last_input_at;\n"
        "volatile uint64_t noblelte_last_input_at;\n"
        "extern bool noblelte_torch_set(unsigned level);\n"
        "extern unsigned noblelte_torch_get(void);",
        "a5xelte_keys.c activity & torch decls",
    )
    replace_exact(
        keys_path,
        "\t\t\t\t\tif (key == 0 && down) {\n"
        "\t\t\t\t\t\ta5xelte_power_pressed_at = mach_absolute_time();\n"
        "\t\t\t\t\t}\n"
        "\t\t\t\t\tsweet_hid_key((int)key, down);",
        "\t\t\t\t\tnoblelte_last_input_at = mach_absolute_time();\n"
        "\t\t\t\t\tif (key == 0 && down) {\n"
        "\t\t\t\t\t\ta5xelte_power_pressed_at = noblelte_last_input_at;\n"
        "\t\t\t\t\t}\n"
        "\t\t\t\t\tsweet_hid_key((int)key, down);\n"
        "\t\t\t\t\t{\n"
        "\t\t\t\t\t\tstatic bool torch_combo;\n"
        "\t\t\t\t\t\tbool both_vol = ((sample & ((1u << 2) | (1u << 3))) == 0);\n"
        "\t\t\t\t\t\tif (both_vol && !torch_combo) {\n"
        "\t\t\t\t\t\t\ttorch_combo = true;\n"
        "\t\t\t\t\t\t\t(void)noblelte_torch_set(noblelte_torch_get() ? 0u : 6u);\n"
        "\t\t\t\t\t\t} else if (!both_vol) {\n"
        "\t\t\t\t\t\t\ttorch_combo = false;\n"
        "\t\t\t\t\t\t}\n"
        "\t\t\t\t\t}",
        "a5xelte_keys.c activity timestamp & vol+- torch toggle",
    )

    # 3. herolte_touch.c: STMicro FTS5AD56 @ 0x49 on HSI2C_7 + S2MPS15/S2MPB02 supplies
    touch_path = xnu_dir / "bsd/dev/herolte_touch.c"
    assert touch_path.exists(), f"missing {touch_path}"
    touch_path.write_text(NOBLELTE_TOUCH_C, encoding="utf-8")
    print("OK [herolte_touch.c Note 5 FTS5AD56] -> herolte_touch.c")

    # 4. herolte_gpu.c: Exynos 7420 PCIe1 Wi-Fi + guard S7-only MMIO threads
    gpu_path = xnu_dir / "bsd/dev/herolte_gpu.c"
    gpu_text = gpu_path.read_text(encoding="utf-8")

    # Replace hg_wifi_thread block from extern herolte_wifi_firmware (or comment above) up to herolte_gpu_probe
    wifi_pat = re.compile(
        r"/\*\s*\n \* Boot-arg herowifi=1,.*?^void\s*\nherolte_gpu_probe\(void\)",
        re.MULTILINE | re.DOTALL,
    )
    m = wifi_pat.search(gpu_text)
    assert m is not None, "could not locate hg_wifi_thread block in bsd/dev/herolte_gpu.c"
    gpu_text = gpu_text[: m.start()] + NOBLELTE_WIFI_BLOCK + "void\nherolte_gpu_probe(void)" + gpu_text[m.end() :]
    print("OK [herolte_gpu.c Exynos 7420 PCIe1 Wi-Fi] -> herolte_gpu.c")

    # Guard unconditional hg_bus_thread launch (only start if herobus=1)
    old_bus = (
        "\tif (kernel_thread_start(hg_bus_thread, NULL, &thread) == KERN_SUCCESS) {\n"
        "\t\tthread_deallocate(thread);\n"
        "\t}"
    )
    new_bus = (
        "\tint bus_on = 0;\n"
        "\tPE_parse_boot_argn(\"herobus\", &bus_on, sizeof(bus_on));\n"
        "\tif (bus_on && kernel_thread_start(hg_bus_thread, NULL, &thread) == KERN_SUCCESS) {\n"
        "\t\tthread_deallocate(thread);\n"
        "\t}"
    )
    assert gpu_text.count(old_bus) == 1, f"expected 1 hg_bus_thread launch, found {gpu_text.count(old_bus)}"
    gpu_text = gpu_text.replace(old_bus, new_bus, 1)
    print("OK [herolte_gpu.c guard hg_bus_thread] -> herolte_gpu.c")

    # Default S7-only herovgr/herofb2 to 0 on Note 5; keep Note 5 heropower=1, herotmu=1 ON!
    for old_s, new_s, lbl in [
        ('\t\tuint32_t on = 1;\n\t\tPE_parse_boot_argn("herovgr", &on, sizeof(on));',
         '\t\tuint32_t on = 0;\n\t\tPE_parse_boot_argn("herovgr", &on, sizeof(on));',
         "herovgr default 0"),
        ('\tuint32_t on = 1;\n\tPE_parse_boot_argn("herofb2", &on, sizeof(on));',
         '\tuint32_t on = 0;\n\tPE_parse_boot_argn("herofb2", &on, sizeof(on));',
         "herofb2 default 0"),
        ('\tnotefe_bright_level = level;',
         '\tnotefe_bright_level = level;\n\t{\n\t\textern volatile uint32_t noblelte_bright_gen;\n\t\tnoblelte_bright_gen++;\n\t}',
         "herolte_gpu.c noblelte_bright_gen bump"),
        ('\tif (power &&\n\t    kernel_thread_start(hg_power_thread, NULL, &thread) == KERN_SUCCESS) {',
         '\t/* Note 5: real PE_halt_restart (PS_HOLD power-off + SWRESET) */\n'
         '\tnoble_halt_pmu = ml_io_map(0x105c0000u, 0x4000u);\n'
         '\tPE_halt_restart = noblelte_halt_restart;\n'
         '\tif (power &&\n\t    kernel_thread_start(hg_power_thread, NULL, &thread) == KERN_SUCCESS) {',
         "herolte_gpu.c hook PE_halt_restart + launch hg_power_thread"),
    ]:
        assert gpu_text.count(old_s) == 1, f"[{lbl}] expected 1 match, found {gpu_text.count(old_s)}"
        gpu_text = gpu_text.replace(old_s, new_s, 1)
        print(f"OK [{lbl}] -> herolte_gpu.c")

    # Replace hg_power_thread with Note 5 Exynos 7420 TMU + A57 core parking + thermal shutdown
    pwr_re = re.compile(
        r"static void\s*\nhg_power_thread\(__unused void \*arg, __unused wait_result_t wr\)\s*\n\{.*?^\}\s*\n",
        re.MULTILINE | re.DOTALL,
    )
    # Match balanced hg_power_thread body up to the comment/function before hg_twrp_thread or notefe_zc
    pwr_anchor = "static void\nhg_power_thread(__unused void *arg, __unused wait_result_t wr)"
    assert gpu_text.count(pwr_anchor) == 1, f"expected 1 hg_power_thread anchor, found {gpu_text.count(pwr_anchor)}"
    gpu_text = gpu_text.replace(
        pwr_anchor,
        "volatile uint32_t noblelte_bright_gen;\n\n" + NOBLELTE_POWER_BLOCK +
        "static void\nhg_power_thread(void *arg, wait_result_t wr)\n{\n"
        "\t(void)hp_tmu_pa;\n\t(void)hp_boot_mhz;\n\tnoblelte_power_thread(arg, wr);\n}\n\n"
        "__attribute__((unused)) static void\nhg_power_thread_unused(__unused void *arg, __unused wait_result_t wr)",
        1,
    )
    print("OK [herolte_gpu.c Note 5 Exynos 7420 TMU/A57 power block] -> herolte_gpu.c")

    # Default herogpu=0 in herolte_gpu_probe (until Mali-T760 bringup) + arm AVC panic recorder
    old_gpu_en = "\tint enabled = 1;\n\tthread_t thread;\n\tuint32_t twrp = 0;"
    new_gpu_en = (
        "\tint enabled = 0;\n"
        "\tthread_t thread;\n"
        "\tuint32_t twrp = 0;\n"
        "\textern void noblelte_panic_hook_init(void);\n"
        "\tnoblelte_panic_hook_init();"
    )
    if gpu_text.count(old_gpu_en) == 1:
        gpu_text = gpu_text.replace(old_gpu_en, new_gpu_en, 1)
        print("OK [herogpu default 0 + panic hook init] -> herolte_gpu.c")
    else:
        raise AssertionError("herogpu enabled line differed in herolte_gpu_probe")

    gpu_path.write_text(gpu_text, encoding="utf-8")

    # 5. herolte_wifi.c: dynamic HW_RAMBASE (supports BCM4359 rev>=9 @ 0x160000 and rev<9 / BCM4358 @ 0x180000)
    wifi_path = xnu_dir / "bsd/dev/herolte_wifi.c"
    replace_exact(
        wifi_path,
        "#define HW_RAMBASE      0x160000u           /* a 4359 of revision 9 or later */",
        "static uint32_t hw_rambase = 0x160000u;\n#define HW_RAMBASE      hw_rambase",
        "herolte_wifi.c dynamic hw_rambase decl",
    )
    replace_exact(
        wifi_path,
        '\tprintf("HEROLTE WIFI: chip %#x, cores from %#x:\\n", chip, erom);',
        '\t{\n\t\tuint32_t cid = chip & 0xffffu, crev = (chip >> 16) & 0xfu;\n'
        '\t\thw_rambase = (cid == 0x4359u && crev >= 9u) ? 0x160000u : 0x180000u;\n'
        '\t\tprintf("HEROLTE WIFI: chip %#x (id=%#x rev=%u rambase=%#x), cores from %#x:\\n", chip, cid, crev, hw_rambase, erom);\n\t}',
        "herolte_wifi.c dynamic hw_rambase select",
    )

    # 6. Note 5 MAX77833 fuel gauge (herofg=1), haptic/charger S7 stubs off, SweetFramebuffer 2x/brightness/15s idle lock
    bat_path = xnu_dir / "bsd/dev/herolte_battery.c"
    replace_exact(
        bat_path,
        "#define FG_PINS_PA      0x136d0000u     /* GPI0 +0x00, GPD0 +0x20, GPD1 +0x40 */\n"
        "/* GPD1 pins 0/1 (HSI2C_0, speaker amp) are left as found. */\n"
        "#define FG_GPD1         0x40\n"
        "#define FG_ADDR         0x36u\n"
        "#define FG_REPCAP       0x05\n"
        "#define FG_REPSOC       0x06\n"
        "#define FG_VCELL        0x09\n"
        "#define FG_CURRENT      0x0a\n"
        "#define FG_FULLCAP      0x10",
        "#define FG_PINS_PA      0x13470000u     /* Note 5 pinctrl@13470000: GPD2 +0x0e0 */\n"
        "/* GPD2-2/3 = HSI2C_1 (MAX77833 fuel gauge); GPD2-0/1 (amp) & GPD2-6/7 (S2MPB02) untouched. */\n"
        "#define FG_GPD1         0x0e0\n"
        "#define FG_ADDR         0x36u\n"
        "#define FG_REPCAP       0x000au\n"
        "#define FG_REPSOC       0x000cu\n"
        "#define FG_TEMP         0x0010u\n"
        "#define FG_VCELL        0x0012u\n"
        "#define FG_CURRENT      0x0014u\n"
        "#define FG_FULLCAP      0x0020u",
        "herolte_battery.c Note 5 MAX77833 regs & GPD2 pins",
    )
    replace_exact(
        bat_path,
        "\t\tif (receive) {\n"
        "\t\t\twhile (done < count && ((fg_rd(fg_i2c, HSI2C_FIFO_STAT) >> 16) & 0x7fu)) {\n"
        "\t\t\t\tbytes[done++] = (uint8_t)fg_rd(fg_i2c, HSI2C_RX_DATA);\n"
        "\t\t\t}\n"
        "\t\t} else {\n"
        "\t\t\twhile (done < count && !(fg_rd(fg_i2c, HSI2C_FIFO_STAT) & (1u << 7))) {\n"
        "\t\t\t\tfg_wr(fg_i2c, HSI2C_TX_DATA, bytes[done++]);\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t\tif (done == count && (xfer_done || (receive && stop))) {\n"
        "\t\t\tfg_wr(fg_i2c, HSI2C_INT_EN, 0);\n"
        "\t\t\tif (!stop) {\n"
        "\t\t\t\treturn true;\n"
        "\t\t\t}\n"
        "\t\t\tfor (unsigned n = 0; n < 10000; n++) {\n"
        "\t\t\t\tif (!(fg_rd(fg_i2c, HSI2C_TRANS) & (1u << 17))) {\n"
        "\t\t\t\t\treturn true;\n"
        "\t\t\t\t}\n"
        "\t\t\t\tdelay(1);\n"
        "\t\t\t}\n"
        "\t\t\tbreak;\n"
        "\t\t}\n"
        "\t\tdelay(1);",
        "\t\tif (receive) {\n"
        "\t\t\tunsigned avail = (fg_rd(fg_i2c, HSI2C_FIFO_STAT) >> 16) & 0x7fu;\n"
        "\t\t\twhile (done < count && avail > 0) {\n"
        "\t\t\t\tbytes[done++] = (uint8_t)fg_rd(fg_i2c, HSI2C_RX_DATA);\n"
        "\t\t\t\tavail--;\n"
        "\t\t\t}\n"
        "\t\t} else {\n"
        "\t\t\tunsigned tries = 0;\n"
        "\t\t\twhile (done < count && tries < 32 && !(fg_rd(fg_i2c, HSI2C_FIFO_STAT) & (1u << 7))) {\n"
        "\t\t\t\tfg_wr(fg_i2c, HSI2C_TX_DATA, bytes[done++]);\n"
        "\t\t\t\ttries++;\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t\tif (done == count && (xfer_done || (receive && stop))) {\n"
        "\t\t\tfg_wr(fg_i2c, HSI2C_INT_EN, 0);\n"
        "\t\t\tif (!stop) {\n"
        "\t\t\t\treturn true;\n"
        "\t\t\t}\n"
        "\t\t\tfor (unsigned n = 0; n < 10000; n++) {\n"
        "\t\t\t\tif (!(fg_rd(fg_i2c, HSI2C_TRANS) & (1u << 17))) {\n"
        "\t\t\t\t\treturn true;\n"
        "\t\t\t\t}\n"
        "\t\t\t\tdelay(1);\n"
        "\t\t\t}\n"
        "\t\t\tbreak;\n"
        "\t\t}\n"
        "\t\tdelay(5);",
        "herolte_battery.c Exynos 7420 RX FIFO pop fix",
    )
    replace_exact(
        bat_path,
        "static bool\n"
        "fg_word(uint8_t reg, uint16_t *value)\n"
        "{\n"
        "\tuint8_t b[2];\n"
        "\tfor (unsigned attempt = 0; attempt < 3; attempt++) {\n"
        "\t\tlck_mtx_lock(&fg_bus_mtx);\n"
        "\t\tfg_addr = FG_ADDR;\n"
        "\t\tbool ok = fg_message(false, &reg, 1, false) && fg_message(true, b, 2, true);\n"
        "\t\tlck_mtx_unlock(&fg_bus_mtx);\n"
        "\t\tif (ok) {\n"
        "\t\t\t*value = (uint16_t)(b[0] | (b[1] << 8));\n"
        "\t\t\treturn true;\n"
        "\t\t}\n"
        "\t\tdelay(500);\n"
        "\t}\n"
        "\treturn false;\n"
        "}",
        "static bool\n"
        "fg_word(uint16_t reg, uint16_t *value)\n"
        "{\n"
        "\tuint8_t b[2];\n"
        "\tfor (unsigned attempt = 0; attempt < 4; attempt++) {\n"
        "\t\tuint8_t wb[2] = { (uint8_t)(reg & 0xffu), (uint8_t)(reg >> 8) };\n"
        "\t\tbool stop_tx = (attempt >= 2);\n"
        "\t\tlck_mtx_lock(&fg_bus_mtx);\n"
        "\t\tfg_addr = FG_ADDR;\n"
        "\t\tbool ok = fg_message(false, wb, 2, stop_tx) && fg_message(true, b, 2, true);\n"
        "\t\tlck_mtx_unlock(&fg_bus_mtx);\n"
        "\t\tif (ok) {\n"
        "\t\t\t*value = (uint16_t)(b[0] | (b[1] << 8));\n"
        "\t\t\treturn true;\n"
        "\t\t}\n"
        "\t\tdelay(500);\n"
        "\t}\n"
        "\treturn false;\n"
        "}",
        "herolte_battery.c 16-bit LE MAX77833 fg_word",
    )
    replace_exact(
        bat_path,
        "\t\tif (i2c && fg_pins) {\n"
        "\t\t\tuint32_t con = fg_rd(fg_pins, FG_GPD1);\n"
        "\t\t\tprintf(\"HEROLTE FG: GPD1 con=%#x dat=%#x pud=%#x; HSI2C ctl=%#x conf=%#x (as found)\\n\",\n"
        "\t\t\t    con, fg_rd(fg_pins, FG_GPD1 + 4), fg_rd(fg_pins, FG_GPD1 + 8),\n"
        "\t\t\t    fg_rd(i2c, HSI2C_CTL), fg_rd(i2c, HSI2C_CONF));\n"
        "\t\t\t/* GPD1-2/3 to HSI2C (function 2), no pulls, as the DTB hs-i2c1-bus.\n"
        "\t\t\t * The phone left them as outputs (con 0x1100). */\n"
        "\t\t\tfg_wr(fg_pins, FG_GPD1 + 8, fg_rd(fg_pins, FG_GPD1 + 8) & ~0xf0u);\n"
        "\t\t\tfg_wr(fg_pins, FG_GPD1, (con & ~0xff00u) | 0x2200u);\n"
        "\t\t\tfg_i2c = i2c;\n"
        "\t\t\tfg_bus_init();\n"
        "\t\t}",
        "\t\tvm_offset_t peric0 = ml_io_map(0x13610000u, 0x1000);\n"
        "\t\tif (peric0) {\n"
        "\t\t\tfg_wr(peric0, 0x900, fg_rd(peric0, 0x900) | (1u << 9)); /* PCLK_HSI2C1 */\n"
        "\t\t}\n"
        "\t\tif (i2c && fg_pins) {\n"
        "\t\t\tuint32_t con = fg_rd(fg_pins, FG_GPD1);\n"
        "\t\t\tprintf(\"NOBLELTE FG: GPD2 con=%#x dat=%#x pud=%#x; HSI2C1 ctl=%#x conf=%#x (as found)\\n\",\n"
        "\t\t\t    con, fg_rd(fg_pins, FG_GPD1 + 4), fg_rd(fg_pins, FG_GPD1 + 8),\n"
        "\t\t\t    fg_rd(i2c, HSI2C_CTL), fg_rd(i2c, HSI2C_CONF));\n"
        "\t\t\t/* Note 5 hs-i2c1-bus: GPD2-2/3 to HSI2C1 (func 2), pull-up enabled. */\n"
        "\t\t\tfg_wr(fg_pins, FG_GPD1 + 8, (fg_rd(fg_pins, FG_GPD1 + 8) & ~0xf0u) | 0xf0u);\n"
        "\t\t\tfg_wr(fg_pins, FG_GPD1, (con & ~0xff00u) | 0x2200u);\n"
        "\t\t\tfg_i2c = i2c;\n"
        "\t\t\tfg_bus_init();\n"
        "\t\t}",
        "herolte_battery.c Note 5 PCLK_HSI2C1 + GPD2-2/3",
    )
    replace_exact(
        bat_path,
        "\tif (fg_word(0x08, &temp)) {",
        "\tif (fg_word(FG_TEMP, &temp)) {",
        "herolte_battery.c Note 5 TEMP reg 0x0010",
    )
    replace_exact(
        bat_path,
        "\t*rem_mah = rem / 2u;\n\t*full_mah = full / 2u;\n\treturn 0;",
        "\t*rem_mah = rem / 2u;\n\t*full_mah = full / 2u;\n"
        "\t{\n"
        "\t\tstatic unsigned fg_logged;\n"
        "\t\tif (fg_logged++ == 0 || fg_logged % 20 == 0) {\n"
        "\t\t\tprintf(\"NOBLELTE FG: %u%% %u mV %d mA rem=%u/%u mAh temp=%d.%u C\\n\",\n"
        "\t\t\t    *percent, *mv, *ma, *rem_mah, *full_mah, herolte_fg_temp_dc / 10,\n"
        "\t\t\t    (unsigned)(herolte_fg_temp_dc < 0 ? -herolte_fg_temp_dc : herolte_fg_temp_dc) % 10);\n"
        "\t\t}\n"
        "\t}\n"
        "\treturn 0;",
        "herolte_battery.c log Note 5 FG reading",
    )
    bat_txt = bat_path.read_text(encoding="utf-8")
    if "herolte_chg_poll(bool *external, bool *charging, bool *full)\n{" in bat_txt:
        replace_exact(
            bat_path,
            "herolte_chg_poll(bool *external, bool *charging, bool *full)\n{",
            "herolte_chg_poll(bool *external, bool *charging, bool *full)\n{\n"
            "\tint chg_en = 0;\n"
            "\tPE_parse_boot_argn(\"herochg\", &chg_en, sizeof(chg_en));\n"
            "\tif (!chg_en) {\n"
            "\t\treturn -1; /* Note 5 uses MAX77833 MFD, not MAX77854 charger @ 0x69 */\n"
            "\t}",
            "herolte_battery.c skip S7 charger 0x69 by default",
        )
    replace_exact(
        bat_path,
        '\tuint32_t on = 1;\n\tPE_parse_boot_argn("herohaptic", &on, sizeof(on));',
        '\tuint32_t on = 0;\n\tPE_parse_boot_argn("herohaptic", &on, sizeof(on));',
        "herolte_battery.c herohaptic default 0",
    )
    drop_path = xnu_dir / "bsd/dev/herolte_drop.c"
    if drop_path.exists():
        dt = drop_path.read_text(encoding="utf-8")
        if 'kick = 1;\n\t\tPE_parse_boot_argn("herochgwdt"' in dt:
            replace_exact(
                drop_path,
                '\t\tkick = 1;\n\t\tPE_parse_boot_argn("herochgwdt", &kick, sizeof(kick));',
                '\t\tkick = 0;\n\t\tPE_parse_boot_argn("herochgwdt", &kick, sizeof(kick));',
                "herolte_drop.c herochgwdt default 0",
            )

    fb_path = xnu_dir / "iokit/Kernel/arm/SweetFramebuffer.cpp"
    replace_exact(
        fb_path,
        '\t\tint no_sync = 0;\n\t\tPE_parse_boot_argn("sweetfb_nosync", &no_sync, sizeof(no_sync));',
        '\t\tint no_sync = 1; /* Note 5: Exynos 7420 DECON is 0x13930000, not 0x13960000 */\n'
        '\t\tPE_parse_boot_argn("sweetfb_nosync", &no_sync, sizeof(no_sync));',
        "SweetFramebuffer.cpp sweetfb_nosync default 1",
    )
    # Relocate SweetFramebuffer hardcoded 0xa0000000 / 0xa0400000 display surfaces to 0x8e000000..0x8effffff
    # so they NEVER collide with Note 5 managed XNU DRAM at 0x90000000..0xd8000000!
    replace_exact(
        fb_path,
        "fSurface = sweet_surface_create_physical(0xa0000000ULL,",
        "fSurface = sweet_surface_create_physical(0x8e000000ULL,",
        "SweetFramebuffer.cpp relocate default surface 0xa0000000 -> 0x8e000000",
    )
    fb_text2 = fb_path.read_text(encoding="utf-8")
    zc_cnt = fb_text2.count("0xa0400000ULL")
    assert zc_cnt == 3, f"[SweetFramebuffer.cpp 0xa0400000ULL] expected 3 matches, found {zc_cnt}"
    fb_path.write_text(fb_text2.replace("0xa0400000ULL", "0x8e400000ULL"), encoding="utf-8")
    print("OK [SweetFramebuffer.cpp relocate notefe_zc pool 0xa0400000 -> 0x8e400000] -> SweetFramebuffer.cpp")

    # SweetFramebuffer.cpp v7 upgrades:
    #   - sweetfb_scale=2 exact 2x parallel copy (720x1280 -> 1440x2560) for 40-60 FPS
    #   - SWAR pixel brightness scaling in sweet_fb_copy_band (1:1 & 2x) and scaledCopy + dirty wake on slider move
    #   - heroidleoff=15 s idle auto-lock after 60 s boot settle + instant OLED black on screen off
    replace_exact(
        fb_path,
        'extern "C" uint64_t a5xelte_power_pressed_at;   /* bsd/dev/a5xelte_keys.c */',
        'extern "C" uint64_t a5xelte_power_pressed_at;   /* bsd/dev/a5xelte_keys.c */\n'
        'extern "C" volatile uint64_t noblelte_last_input_at;\n'
        'extern "C" uint32_t notefe_brightness_get(void);\n'
        'extern "C" volatile uint32_t noblelte_bright_gen;\n'
        'extern "C" void sweet_hid_key(int key, int down);\n'
        'static uint64_t noblelte_fb_start_at;',
        "SweetFramebuffer.cpp v7 externs",
    )
    replace_exact(
        fb_path,
        "\tint scale = 0;\n"
        '\tPE_parse_boot_argn("sweetfb_scale", &scale, sizeof(scale));\n'
        "\tif (scale) {\n"
        "\t\tfScaled = true;\n"
        "\t\tfLogicalW = fWidth * 2 / 3;\n"
        "\t\tfLogicalH = fHeight * 2 / 3;",
        "\tnoblelte_fb_start_at = mach_absolute_time();\n"
        "\tif (noblelte_last_input_at == 0) {\n"
        "\t\tnoblelte_last_input_at = noblelte_fb_start_at;\n"
        "\t}\n"
        "\tint scale = 0;\n"
        '\tPE_parse_boot_argn("sweetfb_scale", &scale, sizeof(scale));\n'
        "\tif (scale) {\n"
        "\t\tfScaled = true;\n"
        "\t\tfLogicalW = (scale == 2) ? (fWidth / 2) : (fWidth * 2 / 3);\n"
        "\t\tfLogicalH = (scale == 2) ? (fHeight / 2) : (fHeight * 2 / 3);",
        "SweetFramebuffer.cpp support sweetfb_scale=2 (720x1280)",
    )
    replace_exact(
        fb_path,
        "struct sweet_fb_copy_job {\n"
        "\tuintptr_t       dst;\n"
        "\tuintptr_t       src;\n"
        "\tuint64_t        dstStride, srcStride;\n"
        "\tsize_t          rowBytes;\n"
        "\tint32_t         rows;\n"
        "};",
        "struct sweet_fb_copy_job {\n"
        "\tuintptr_t       dst;\n"
        "\tuintptr_t       src;\n"
        "\tuint64_t        dstStride, srcStride;\n"
        "\tsize_t          rowBytes;\n"
        "\tint32_t         rows;\n"
        "\tuint32_t        srcW;\n"
        "\tbool            scale2x;\n"
        "};",
        "SweetFramebuffer.cpp add scale2x fields to copy job",
    )
    replace_exact(
        fb_path,
        "static void\n"
        "sweet_fb_copy_band(const struct sweet_fb_copy_job *job, uint32_t band, uint32_t bands)\n"
        "{\n"
        "\tint32_t first = (int32_t)((int64_t)job->rows * band / bands);\n"
        "\tint32_t last = (int32_t)((int64_t)job->rows * (band + 1) / bands);\n"
        "\tfor (int32_t y = first; y < last; y++) {\n"
        "\t\tmemcpy((void *)(job->dst + (uint64_t)y * job->dstStride),\n"
        "\t\t    (const void *)(job->src + (uint64_t)y * job->srcStride), job->rowBytes);\n"
        "\t}\n"
        "}",
        "static inline uint32_t\n"
        "sweet_scale_px(uint32_t px, uint32_t lvl)\n"
        "{\n"
        "\tuint32_t rb = ((px & 0x00ff00ffu) * lvl) >> 8;\n"
        "\tuint32_t g = (((px >> 8) & 0xffu) * lvl) >> 8;\n"
        "\treturn (px & 0xff000000u) | (rb & 0x00ff00ffu) | (g << 8);\n"
        "}\n\n"
        "static void\n"
        "sweet_fb_copy_band(const struct sweet_fb_copy_job *job, uint32_t band, uint32_t bands)\n"
        "{\n"
        "\tint32_t first = (int32_t)((int64_t)job->rows * band / bands);\n"
        "\tint32_t last = (int32_t)((int64_t)job->rows * (band + 1) / bands);\n"
        "\tuint32_t lvl = notefe_brightness_get();\n"
        "\tif (job->scale2x) {\n"
        "\t\tuint32_t sw = job->srcW;\n"
        "\t\tfor (int32_t y = first; y < last; y++) {\n"
        "\t\t\tconst uint32_t *in = (const uint32_t *)(job->src + (uint64_t)y * job->srcStride);\n"
        "\t\t\tuint64_t *o0 = (uint64_t *)(job->dst + (uint64_t)(y * 2) * job->dstStride);\n"
        "\t\t\tuint64_t *o1 = (uint64_t *)(job->dst + (uint64_t)(y * 2 + 1) * job->dstStride);\n"
        "\t\t\tif (lvl >= 255u) {\n"
        "\t\t\t\tfor (uint32_t x = 0; x < sw; x++) {\n"
        "\t\t\t\t\tuint64_t px = in[x];\n"
        "\t\t\t\t\tuint64_t p = px | (px << 32);\n"
        "\t\t\t\t\to0[x] = p;\n"
        "\t\t\t\t\to1[x] = p;\n"
        "\t\t\t\t}\n"
        "\t\t\t} else {\n"
        "\t\t\t\tfor (uint32_t x = 0; x < sw; x++) {\n"
        "\t\t\t\t\tuint64_t px = sweet_scale_px(in[x], lvl);\n"
        "\t\t\t\t\tuint64_t p = px | (px << 32);\n"
        "\t\t\t\t\to0[x] = p;\n"
        "\t\t\t\t\to1[x] = p;\n"
        "\t\t\t\t}\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tif (lvl >= 255u) {\n"
        "\t\tfor (int32_t y = first; y < last; y++) {\n"
        "\t\t\tmemcpy((void *)(job->dst + (uint64_t)y * job->dstStride),\n"
        "\t\t\t    (const void *)(job->src + (uint64_t)y * job->srcStride), job->rowBytes);\n"
        "\t\t}\n"
        "\t} else {\n"
        "\t\tuint32_t nw = (uint32_t)(job->rowBytes / 4);\n"
        "\t\tfor (int32_t y = first; y < last; y++) {\n"
        "\t\t\tconst uint32_t *in = (const uint32_t *)(job->src + (uint64_t)y * job->srcStride);\n"
        "\t\t\tuint32_t *out = (uint32_t *)(job->dst + (uint64_t)y * job->dstStride);\n"
        "\t\t\tfor (uint32_t x = 0; x < nw; x++) {\n"
        "\t\t\t\tout[x] = sweet_scale_px(in[x], lvl);\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t}\n"
        "}",
        "SweetFramebuffer.cpp parallel 2x + brightness band copy",
    )
    replace_exact(
        fb_path,
        "\tstruct sweet_fb_copy_job job = { dst, src, dstStride, srcStride, rowBytes, rows };",
        "\tstruct sweet_fb_copy_job job = { dst, src, dstStride, srcStride, rowBytes, rows, 0, false };",
        "SweetFramebuffer.cpp init job in sweet_fb_copy_rows",
    )
    replace_exact(
        fb_path,
        "AppleCLCD::scaledCopy(uintptr_t src, uint32_t srcRowBytes, int32_t dx, int32_t dy,\n"
        "    int32_t w, int32_t h)\n"
        "{\n"
        "\tstatic uint16_t column[2048];",
        "AppleCLCD::scaledCopy(uintptr_t src, uint32_t srcRowBytes, int32_t dx, int32_t dy,\n"
        "    int32_t w, int32_t h)\n"
        "{\n"
        "\tif (w > 0 && h > 0 && fLogicalW * 2 == fWidth && fLogicalH * 2 == fHeight) {\n"
        "\t\tint32_t cw = (dx + w > (int32_t)fLogicalW) ? ((int32_t)fLogicalW - dx) : w;\n"
        "\t\tint32_t ch = (dy + h > (int32_t)fLogicalH) ? ((int32_t)fLogicalH - dy) : h;\n"
        "\t\tif (dx < 0 || dy < 0 || cw <= 0 || ch <= 0) {\n"
        "\t\t\treturn 0;\n"
        "\t\t}\n"
        "\t\tstruct sweet_fb_copy_job job = {\n"
        "\t\t\tfPixels + (uint64_t)(dy * 2) * fRowBytes + (uint64_t)(dx * 2) * 4,\n"
        "\t\t\tsrc, fRowBytes, srcRowBytes, (size_t)cw * 8, ch, (uint32_t)cw, true\n"
        "\t\t};\n"
        "\t\tuint32_t helpers = sweet_fb_copy_helpers;\n"
        "\t\tif (helpers == 0 || ch < 64) {\n"
        "\t\t\tsweet_fb_copy_band(&job, 0, 1);\n"
        "\t\t} else {\n"
        "\t\t\tIOLockLock(sweet_fb_copy_lock);\n"
        "\t\t\tsweet_fb_copy = job;\n"
        "\t\t\tsweet_fb_copy_pending = helpers;\n"
        "\t\t\tsweet_fb_copy_generation++;\n"
        "\t\t\tIOLockWakeup(sweet_fb_copy_lock, &sweet_fb_copy_generation, false);\n"
        "\t\t\tIOLockUnlock(sweet_fb_copy_lock);\n"
        "\t\t\tsweet_fb_copy_band(&job, 0, helpers + 1);\n"
        "\t\t\tIOLockLock(sweet_fb_copy_lock);\n"
        "\t\t\twhile (sweet_fb_copy_pending != 0) {\n"
        "\t\t\t\tIOLockSleep(sweet_fb_copy_lock, &sweet_fb_copy_pending, THREAD_UNINT);\n"
        "\t\t\t}\n"
        "\t\t\tIOLockUnlock(sweet_fb_copy_lock);\n"
        "\t\t}\n"
        "\t\treturn (uint64_t)cw * 2u * (uint64_t)ch * 2u * 4u;\n"
        "\t}\n"
        "\tstatic uint16_t column[2048];",
        "SweetFramebuffer.cpp parallel 2x fastpath in scaledCopy",
    )
    replace_exact(
        fb_path,
        "\t\t\tconst uint32_t *in = (const uint32_t *)(src + (uint64_t)r * srcRowBytes);\n"
        "\t\t\tfor (int32_t x = 0; x < pw; x++) {\n"
        "\t\t\t\tout[x] = in[column[x]];\n"
        "\t\t\t}",
        "\t\t\tconst uint32_t *in = (const uint32_t *)(src + (uint64_t)r * srcRowBytes);\n"
        "\t\t\tuint32_t lvl = notefe_brightness_get();\n"
        "\t\t\tif (lvl >= 255u) {\n"
        "\t\t\t\tfor (int32_t x = 0; x < pw; x++) {\n"
        "\t\t\t\t\tout[x] = in[column[x]];\n"
        "\t\t\t\t}\n"
        "\t\t\t} else {\n"
        "\t\t\t\tfor (int32_t x = 0; x < pw; x++) {\n"
        "\t\t\t\t\tout[x] = sweet_scale_px(in[column[x]], lvl);\n"
        "\t\t\t\t}\n"
        "\t\t\t}",
        "SweetFramebuffer.cpp brightness scaling in scaledCopy fallback",
    )
    replace_exact(
        fb_path,
        "\tif (fb->fPowerOff) {\n"
        "\t\t/* Fade out: halve every channel each vsync, then black, then idle. */\n"
        "\t\tuint32_t step = fb->fFadeStep;\n"
        "\t\tif (step <= 6) {\n"
        "\t\t\tfb->fFadeStep = step + 1;\n"
        "\t\t}\n"
        "\t\tIOLockUnlock(fb->fLock);\n"
        "#if defined(ARM64_BOARD_CONFIG_HEROLTE)\n"
        "\t\tif (step == 0) {\n"
        "\t\t\tnotefe_zc_off();        /* (0425) the fade is drawn into G1's buffer */\n"
        "\t\t\therolte_fb_primary();\n"
        "\t\t}\n"
        "#endif\n"
        "\t\tif (step <= 6) {\n"
        "\t\t\tfor (uint32_t y = 0; y < fb->fHeight; y++) {\n"
        "\t\t\t\tvolatile uint32_t *row = (volatile uint32_t *)(fb->fPixels + (uint64_t)y * fb->fRowBytes);\n"
        "\t\t\t\tfor (uint32_t x = 0; x < fb->fWidth; x++) {\n"
        "\t\t\t\t\trow[x] = step < 6 ? (row[x] >> 1) & 0x7f7f7f7f : 0;\n"
        "\t\t\t\t}\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "#if defined(ARM64_BOARD_CONFIG_HEROLTE)\n"
        "\t\tif (step > 6) {\n"
        "\t\t\t/* (0330) black and off: 5 ticks a second instead of 60, so that whatever waits for them sleeps */\n"
        "\t\t\tfb->fVsyncNext = 0;\n"
        "\t\t\tsender->setTimeoutMS(200);\n"
        "\t\t\treturn;\n"
        "\t\t}\n"
        "#endif\n"
        "\t\tfb->rearmVsync(sender);\n"
        "\t\treturn;\n"
        "\t}",
        "\t{\n"
        "\t\tstatic uint32_t fb_bright_gen;\n"
        "\t\tuint32_t bgen = noblelte_bright_gen;\n"
        "\t\tif (bgen != fb_bright_gen && !fb->fPowerOff) {\n"
        "\t\t\tfb_bright_gen = bgen;\n"
        "\t\t\tfb->fDirty = true;\n"
        "\t\t}\n"
        "\t}\n"
        "\tif (fb->fPowerOff) {\n"
        "\t\t/* Instant clean OLED black (0 mW) then drop to 5 Hz idle ticks. */\n"
        "\t\tuint32_t step = fb->fFadeStep;\n"
        "\t\tif (step == 0) {\n"
        "\t\t\tfb->fFadeStep = 7;\n"
        "\t\t}\n"
        "\t\tIOLockUnlock(fb->fLock);\n"
        "\t\tif (step == 0) {\n"
        "\t\t\tnotefe_zc_off();\n"
        "\t\t\therolte_fb_primary();\n"
        "\t\t\tmemset((void *)fb->fPixels, 0, (size_t)fb->fHeight * fb->fRowBytes);\n"
        "\t\t}\n"
        "\t\tfb->fVsyncNext = 0;\n"
        "\t\tsender->setTimeoutMS(200);\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tint idle_hid_act = -1; /* 1=press, 0=release, -1=none (called outside fLock below) */\n"
        "\t{\n"
        "\t\tstatic int idle_off_s = -1;\n"
        "\t\tstatic uint64_t idle_sent_at;\n"
        "\t\tstatic bool idle_rel_due;\n"
        "\t\tif (idle_off_s < 0) {\n"
        "\t\t\tidle_off_s = 15;\n"
        "\t\t\tPE_parse_boot_argn(\"heroidleoff\", &idle_off_s, sizeof(idle_off_s));\n"
        "\t\t}\n"
        "\t\tif (idle_rel_due) {\n"
        "\t\t\tidle_rel_due = false;\n"
        "\t\t\tidle_hid_act = 0;\n"
        "\t\t} else if (idle_off_s > 0 && noblelte_fb_start_at != 0) {\n"
        "\t\t\tuint64_t up_ns = 0, idle_ns = 0, sent_ns = 0;\n"
        "\t\t\tuint64_t last = noblelte_last_input_at > noblelte_fb_start_at ? noblelte_last_input_at : noblelte_fb_start_at;\n"
        "\t\t\tabsolutetime_to_nanoseconds(now - noblelte_fb_start_at, &up_ns);\n"
        "\t\t\tabsolutetime_to_nanoseconds(now > last ? (now - last) : 0, &idle_ns);\n"
        "\t\t\tif (idle_sent_at != 0 && now > idle_sent_at) {\n"
        "\t\t\t\tabsolutetime_to_nanoseconds(now - idle_sent_at, &sent_ns);\n"
        "\t\t\t}\n"
        "\t\t\tif (up_ns >= 60ull * NSEC_PER_SEC && idle_ns >= (uint64_t)idle_off_s * NSEC_PER_SEC &&\n"
        "\t\t\t    (idle_sent_at == 0 || last > idle_sent_at || sent_ns >= 30ull * NSEC_PER_SEC)) {\n"
        "\t\t\t\tidle_sent_at = now;\n"
        "\t\t\t\ta5xelte_power_pressed_at = now;\n"
        "\t\t\t\tidle_rel_due = true;\n"
        "\t\t\t\tidle_hid_act = 1;\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t}",
        "SweetFramebuffer.cpp brightness dirty wake + instant OLED black + 15s idle lock",
    )
    replace_exact(
        fb_path,
        "\tIOLockUnlock(fb->fLock);\n"
        "\tif (rec != NULL) {",
        "\tIOLockUnlock(fb->fLock);\n"
        "\tif (idle_hid_act >= 0) {\n"
        "\t\tif (idle_hid_act == 1) {\n"
        '\t\t\tIOLog("NOBLELTE IDLE: locking screen after idle timeout\\n");\n'
        "\t\t}\n"
        "\t\tsweet_hid_key(0, idle_hid_act);\n"
        "\t}\n"
        "\tif (rec != NULL) {",
        "SweetFramebuffer.cpp dispatch idle HID lock outside fLock",
    )
    replace_exact(
        fb_path,
        "\t\t\t\tif (since_ns > 3 * NSEC_PER_SEC) {\n"
        '\t\t\t\t\tIOLog("A5XELTE FB: display-off request ignored (a5fb_keep_on)\\n");\n'
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}",
        "\t\t\t\tuint64_t up_ns = 0;\n"
        "\t\t\t\tif (noblelte_fb_start_at != 0 && mach_absolute_time() > noblelte_fb_start_at) {\n"
        "\t\t\t\t\tabsolutetime_to_nanoseconds(mach_absolute_time() - noblelte_fb_start_at, &up_ns);\n"
        "\t\t\t\t}\n"
        "\t\t\t\tif (since_ns > 3 * NSEC_PER_SEC && up_ns < 60ull * NSEC_PER_SEC) {\n"
        '\t\t\t\t\tIOLog("A5XELTE FB: display-off request ignored (a5fb_keep_on)\\n");\n'
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}",
        "SweetFramebuffer.cpp allow display-off after 60s boot settle",
    )
    replace_exact(
        fb_path,
        "\t\t\tif (off != fFB->fPowerOff) {\n"
        "\t\t\t\tfFB->fPowerOff = off;\n"
        "\t\t\t\tfFB->fFadeStep = 0;\n"
        "\t\t\t\tfFB->fDirty = true;     /* on: redraw the latest frame */\n"
        "\t\t\t}",
        "\t\t\tif (off != fFB->fPowerOff) {\n"
        "\t\t\t\tfFB->fPowerOff = off;\n"
        "\t\t\t\tfFB->fFadeStep = 0;\n"
        "\t\t\t\tfFB->fDirty = true;     /* on: redraw the latest frame */\n"
        "\t\t\t\tif (!off) {\n"
        "\t\t\t\t\tnoblelte_last_input_at = mach_absolute_time();\n"
        "\t\t\t\t}\n"
        "\t\t\t}",
        "SweetFramebuffer.cpp reset idle timer on display on",
    )

    # 6b. Note 5 preserved /proc/avc_msg (0x48204000) panic recorder + opt-in auto-reboot to TWRP (heropanicreboot=1)
    emmc_path = xnu_dir / "bsd/dev/a5xelte_emmc.c"
    replace_exact(
        emmc_path,
        "/* _cnputs may execute in any context. Keep this path free of locks and I/O. */\n"
        "void a5xelte_log_append(const char *c, int size);\n"
        "void\n"
        "a5xelte_log_append(const char *c, int size)\n"
        "{\n"
        "\tif (size <= 0) {\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tuint64_t at = os_atomic_add_orig(&emmc_log_total, (uint64_t)size, relaxed);\n"
        "\tfor (int i = 0; i < size; i++) {\n"
        "\t\temmc_log_ring[(at + (uint64_t)i) % A5_LOG_SIZE] = c[i];\n"
        "\t}\n"
        "}",
        "extern vm_offset_t ml_io_map_wcomb(vm_offset_t phys_addr, vm_size_t size);\n"
        "static vm_offset_t noble_avc_va;\n"
        "static vm_offset_t noble_pmu_va;\n"
        "static uint32_t noble_avc_pos;\n"
        "static int noble_avc_panicked;\n"
        "static int noble_panic_reboot;\n"
        "\n"
        "void noblelte_panic_hook_init(void);\n"
        "void\n"
        "noblelte_panic_hook_init(void)\n"
        "{\n"
        "\tif (noble_avc_va != 0) {\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tint pr = 0;\n"
        "\tPE_parse_boot_argn(\"heropanicreboot\", &pr, sizeof(pr));\n"
        "\tnoble_panic_reboot = pr;\n"
        "\tnoble_pmu_va = ml_io_map(0x105c0000u, 0x1000u);\n"
        "\tvm_offset_t avc = ml_io_map_wcomb(0x48204000u, 0x40000u);\n"
        "\tif (avc) {\n"
        "\t\tstatic const char hdr[] = \"=== NOBLELTE XNU AVC PANIC LOG ===\\n\";\n"
        "\t\tvolatile char *dst = (volatile char *)avc;\n"
        "\t\tfor (uint32_t i = 0; i < sizeof(hdr) - 1; i++) {\n"
        "\t\t\tdst[i] = hdr[i];\n"
        "\t\t}\n"
        "\t\tdst[sizeof(hdr) - 1] = '\\0';\n"
        "\t\t__asm__ volatile (\"dsb sy\" ::: \"memory\");\n"
        "\t\tnoble_avc_pos = (uint32_t)(sizeof(hdr) - 1);\n"
        "\t\tnoble_avc_va = avc;\n"
        "\t}\n"
        "}\n"
        "\n"
        "void noblelte_panic_append(const char *c, int size);\n"
        "void\n"
        "noblelte_panic_append(const char *c, int size)\n"
        "{\n"
        "\tif (size <= 0 || noble_avc_va == 0) {\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tvolatile char *dst = (volatile char *)noble_avc_va;\n"
        "\tif (!noble_avc_panicked) {\n"
        "\t\tnoble_avc_panicked = 1;\n"
        "\t\tuint64_t total = os_atomic_load(&emmc_log_total, relaxed);\n"
        "\t\tuint64_t pre = total > 12288u ? 12288u : total;\n"
        "\t\tuint64_t p0 = total - pre;\n"
        "\t\tfor (uint64_t k = 0; k < pre && noble_avc_pos < 28000u; k++) {\n"
        "\t\t\tchar ch = emmc_log_ring[(p0 + k) % A5_LOG_SIZE];\n"
        "\t\t\tdst[noble_avc_pos++] = ch ? ch : ' ';\n"
        "\t\t}\n"
        "\t\tstatic const char sep[] = \"\\n=== PANIC OUTPUT ===\\n\";\n"
        "\t\tfor (uint32_t k = 0; k < sizeof(sep) - 1 && noble_avc_pos < 31000u; k++) {\n"
        "\t\t\tdst[noble_avc_pos++] = sep[k];\n"
        "\t\t}\n"
        "\t}\n"
        "\tfor (int i = 0; i < size && noble_avc_pos < 32400u; i++) {\n"
        "\t\tdst[noble_avc_pos++] = c[i] ? c[i] : ' ';\n"
        "\t}\n"
        "\tdst[noble_avc_pos] = '\\0';\n"
        "\t__asm__ volatile (\"dsb sy\" ::: \"memory\");\n"
        "\tif (noble_panic_reboot && noble_pmu_va != 0) {\n"
        "\t\tstatic const char end_pat[] = \"report this panic\";\n"
        "\t\tstatic uint32_t pat_idx = 0;\n"
        "\t\tfor (int i = 0; i < size; i++) {\n"
        "\t\t\tif (c[i] == end_pat[pat_idx]) {\n"
        "\t\t\t\tif (++pat_idx == sizeof(end_pat) - 1) {\n"
        "\t\t\t\t\tnoble_panic_reboot = 0;\n"
        "\t\t\t\t\t*(volatile uint32_t *)(noble_pmu_va + 0x808u) = 0x12345678u;\n"
        "\t\t\t\t\t*(volatile uint32_t *)(noble_pmu_va + 0x80cu) = 0x12345674u;\n"
        "\t\t\t\t\t__asm__ volatile (\"dsb sy\" ::: \"memory\");\n"
        "\t\t\t\t\t*(volatile uint32_t *)(noble_pmu_va + 0x400u) = 1u;\n"
        "\t\t\t\t\t__asm__ volatile (\"dsb sy\" ::: \"memory\");\n"
        "\t\t\t\t\tbreak;\n"
        "\t\t\t\t}\n"
        "\t\t\t} else {\n"
        "\t\t\t\tpat_idx = (c[i] == end_pat[0]) ? 1u : 0u;\n"
        "\t\t\t}\n"
        "\t\t}\n"
        "\t}\n"
        "}\n"
        "\n"
        "/* _cnputs may execute in any context. Keep this path free of locks and I/O. */\n"
        "void a5xelte_log_append(const char *c, int size);\n"
        "void\n"
        "a5xelte_log_append(const char *c, int size)\n"
        "{\n"
        "\tif (size <= 0) {\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tuint64_t at = os_atomic_add_orig(&emmc_log_total, (uint64_t)size, relaxed);\n"
        "\tfor (int i = 0; i < size; i++) {\n"
        "\t\temmc_log_ring[(at + (uint64_t)i) % A5_LOG_SIZE] = c[i];\n"
        "\t}\n"
        "}",
        "a5xelte_emmc.c Note 5 AVC panic recorder + heropanicreboot",
    )
    sc_path = xnu_dir / "osfmk/console/serial_console.c"
    replace_exact(
        sc_path,
        "#if defined(ARM64_BOARD_CONFIG_A5XELTE)\n"
        "extern void a5xelte_log_append(const char *c, int size); /* bsd/dev/a5xelte_emmc.c */\n"
        "#endif",
        "#if defined(ARM64_BOARD_CONFIG_A5XELTE)\n"
        "extern void a5xelte_log_append(const char *c, int size); /* bsd/dev/a5xelte_emmc.c */\n"
        "extern void noblelte_panic_append(const char *c, int size);\n"
        "#endif",
        "serial_console.c decl noblelte_panic_append",
    )
    replace_exact(
        sc_path,
        "#if defined(ARM64_BOARD_CONFIG_A5XELTE)\n"
        "\ta5xelte_log_append(c, size);\n"
        "#endif",
        "#if defined(ARM64_BOARD_CONFIG_A5XELTE)\n"
        "\ta5xelte_log_append(c, size);\n"
        "\tif (panic_active()) {\n"
        "\t\tnoblelte_panic_append(c, size);\n"
        "\t}\n"
        "#endif",
        "serial_console.c call noblelte_panic_append on panic",
    )

    # 7. Exynos 7420 UFS (0x15570000) hardware quirks + fast HEROLOG1 flushing:
    #    Verified live on SM-N920L hardware via bare-metal probe:
    #      - S-Boot leaves UFS active & ready (HCS=0x10F, UTRLRSR=1, VS_TXPRDT/RXPRDT=0xC,
    #        VS_NEXUS=0xFFFF), but REG_HCE (+0x34) reads 0x00000000! Checking !(hce & 1)
    #        falsely rejected the live host with ENXIO.
    #      - Sending W-LUN 0xD0 TEST UNIT READY/START STOP UNIT jams Exynos 7420 slot 0
    #        (OCS=0x07), whereas LUN 0 is already Active and responds to TUR & READ(10)
    #        in 13-71 us with OCS=0.
    ufs_path = xnu_dir / "bsd/dev/herolte_ufs.c"
    replace_exact(
        ufs_path,
        '\tuint32_t hce = ufs_rd(REG_HCE), hcs = ufs_rd(REG_HCS);\n'
        '\tif (!(hce & 1) || !(hcs & HCS_DP) || !(hcs & HCS_UTRLRDY)) {\n'
        '\t\tprintf("HEROLTE UFS: host not ready (hce 0x%x hcs 0x%x)\\n", hce, hcs);\n'
        '\t\treturn ENXIO;\n'
        '\t}',
        '\tuint32_t hce = ufs_rd(REG_HCE), hcs = ufs_rd(REG_HCS);\n'
        '\t/* Note 5 Exynos 7420: REG_HCE reads 0 even while HCS=0x10F and UTRLRSR=1 */\n'
        '\tif (!(hcs & HCS_DP) || !(hcs & HCS_UTRLRDY)) {\n'
        '\t\tprintf("HEROLTE UFS: host not ready (hce 0x%x hcs 0x%x)\\n", hce, hcs);\n'
        '\t\treturn ENXIO;\n'
        '\t}\n'
        '\t(void)hce;',
        "herolte_ufs.c Exynos 7420 ignore HCE==0 when HCS ready",
    )
    replace_exact(
        ufs_path,
        'static int\n'
        'ufs_wake_device(void)\n'
        '{\n'
        '\tstatic const uint8_t tur[6] = { 0x00 };\n'
        '\tstatic const uint8_t ssu[6] = { 0x1b, 0, 0, 0, 0x10, 0 };\n'
        '\tint error = 0;\n\n'
        '\tsu.lun = 0xd0;                          /* UFS Device W-LUN */\n'
        '\tfor (int i = 0; i < 3 && (error = ufs_scsi(tur, sizeof(tur), 0, false)); i++) {\n'
        '\t}\n'
        '\tprintf("HEROLTE UFS: device W-LUN TEST UNIT READY %d\\n", error);\n'
        '\tfor (int i = 0; i < 3 && (error = ufs_scsi(ssu, sizeof(ssu), 0, false)); i++) {\n'
        '\t}\n'
        '\tprintf("HEROLTE UFS: START STOP UNIT (ACTIVE) %d\\n", error);\n'
        '\tsu.lun = 0;\n'
        '\treturn error;\n'
        '}',
        'static int\n'
        'ufs_wake_device(void)\n'
        '{\n'
        '\t/* Note 5 Exynos 7420: S-Boot leaves LUN 0 Active; W-LUN 0xD0 jams slot 0 (OCS=0x07). */\n'
        '\tsu.lun = 0;\n'
        '\tprintf("HEROLTE UFS: Exynos 7420 LUN 0 already active (skipping W-LUN 0xD0)\\n");\n'
        '\treturn 0;\n'
        '}',
        "herolte_ufs.c Exynos 7420 skip W-LUN 0xD0 wake",
    )
    replace_exact(
        ufs_path,
        '\tsu.regs = ml_io_map(reg[0], MAX(reg[1], (uintptr_t)HEROLTE_UFS_MAP));\n'
        '\tif (kmem_alloc_contig(kernel_map, &su.dma, DMA_SIZE, PAGE_MASK, 0, 0,\n'
        '\t    KMA_DATA | KMA_ZERO | KMA_PERMANENT, VM_KERN_MEMORY_IOKIT) != KERN_SUCCESS) {',
        '\tif (!su.regs) {\n'
        '\t\tsu.regs = ml_io_map(reg[0], MAX(reg[1], (uintptr_t)HEROLTE_UFS_MAP));\n'
        '\t}\n'
        '\tif (!su.dma && kmem_alloc_contig(kernel_map, &su.dma, DMA_SIZE, PAGE_MASK, 0, 0,\n'
        '\t    KMA_DATA | KMA_ZERO | KMA_PERMANENT, VM_KERN_MEMORY_IOKIT) != KERN_SUCCESS) {',
        "herolte_ufs.c reuse regs/dma in init",
    )
    replace_exact(
        ufs_path,
        '\tfor (;;) {\n'
        '\t\t(void)tsleep(&herolte_log_chan, PZERO, "herolog", hz * 10);',
        '\tuint32_t period = 5;\n'
        '\t{\n'
        '\t\tuint32_t lm = 1;\n'
        '\t\tPE_parse_boot_argn("herolog", &lm, sizeof(lm));\n'
        '\t\tif (lm == 2) {\n'
        '\t\t\tperiod = 2;\n'
        '\t\t}\n'
        '\t}\n'
        '\tfor (bool first_flush = true;; first_flush = false) {\n'
        '\t\t(void)tsleep(&herolte_log_chan, PZERO, "herolog", first_flush ? hz : hz * (int)period);',
        "herolte_ufs.c fast 1s initial + 5s/2s herolog flush",
    )
    replace_exact(
        ufs_path,
        '\tlck_mtx_unlock(&herolte_ufs_lock);\n'
        '\tprintf("HEROLTE UFS: probe done (%d)\\n", error);\n'
        '}',
        '\tlck_mtx_unlock(&herolte_ufs_lock);\n'
        '\tprintf("HEROLTE UFS: probe done (%d)\\n", error);\n'
        '\t{\n'
        '\t\tuint32_t lm = 0;\n'
        '\t\tPE_parse_boot_argn("herolog", &lm, sizeof(lm));\n'
        '\t\tif (lm == 2 && !su.ready) {\n'
        '\t\t\t(void)herolte_ufs_init();\n'
        '\t\t}\n'
        '\t}\n'
        '}',
        "herolte_ufs.c herolog=2 start from ufsprobe",
    )

    # 8. Early panic hook init in pe_init_fiq() (CPU 0, before secondary CPUs start so even SMP panics capture to /proc/avc_msg!)
    replace_exact(
        xnu_dir / "pexpert/arm/pe_fiq.c",
        "\t\ta5_gicd_base = ml_io_map(soc + r[0], r[1]);\n"
        "\t\ta5_gicc_base = ml_io_map(soc + r[2], r[3]);\n"
        "\t}",
        "\t\ta5_gicd_base = ml_io_map(soc + r[0], r[1]);\n"
        "\t\ta5_gicc_base = ml_io_map(soc + r[2], r[3]);\n"
        "\t\textern void noblelte_panic_hook_init(void);\n"
        "\t\tnoblelte_panic_hook_init();\n"
        "\t}",
        "pe_fiq.c early noblelte_panic_hook_init on CPU 0",
    )

    # 9. SweetCPU.cpp: label big cluster Cortex-A57 on Exynos 7420
    replace_exact(
        xnu_dir / "iokit/Kernel/arm/SweetCPU.cpp",
        '\tcpuName = OSSymbol::withCStringNoCopy(cpu->cpu_id < 4 ? "Cortex-A53" : "Mongoose");',
        '\tcpuName = OSSymbol::withCStringNoCopy(cpu->cpu_id < 4 ? "Cortex-A53" : "Cortex-A57");',
        "SweetCPU.cpp Cortex-A57 big cluster name",
    )

    # 10. bsd/dev/herolte_gl.c: built-in Note 5 stability pruner (heropruned=1), sysctl kern.noblelte_torch,
    #     and Note 5 Exynos 7420 AUD UART (0x11460000) BCM4359 Bluetooth bringup.
    gl_path = xnu_dir / "bsd/dev/herolte_gl.c"
    replace_exact(
        gl_path,
        '\tif (strcmp(base, "SiriTTSSynthesizerAU") == 0 || strcmp(base, "KonaSynthesizer") == 0 ||\n'
        '\t    strcmp(base, "MacinTalkAUSP") == 0) {\n'
        '\t\treturn true;\n'
        '\t}',
        '\tif (strcmp(base, "SiriTTSSynthesizerAU") == 0 || strcmp(base, "KonaSynthesizer") == 0 ||\n'
        '\t    strcmp(base, "MacinTalkAUSP") == 0) {\n'
        '\t\treturn true;\n'
        '\t}\n'
        '\t{\n'
        '\t\tstatic int pruned = -1;\n'
        '\t\tif (pruned < 0) {\n'
        '\t\t\tpruned = 1;\n'
        '\t\t\tPE_parse_boot_argn("heropruned", &pruned, sizeof(pruned));\n'
        '\t\t}\n'
        '\t\tif (pruned) {\n'
        '\t\t\tstatic const char *const bloat[] = {\n'
        '\t\t\t\t"fairplayd.H2", "healthd", "remindd", "maild",\n'
        '\t\t\t\t"siriinferenced", "siriknowledged", "siriactionsd", "assistantd",\n'
        '\t\t\t\t"financed", "fitcore", "fitnesscoachingd", "triald",\n'
        '\t\t\t\t"mediaanalysisd", "itunescloudd", "mapspushd", "navd",\n'
        '\t\t\t\t"adprivacyd", "promotedcontentd", "amsengagementd", "watchlistd",\n'
        '\t\t\t\t"ReportCrash", "analyticsd", "aggregated",\n'
        '\t\t\t\t"homed", "cloudd", "searchd", "vmd",\n'
        '\t\t\t\t"searchpartyd", "remotepairingdeviced", "atc", "destinationd",\n'
        '\t\t\t\t"wifianalyticsd", "osanalyticshelper", "wifip2pd", "awdd",\n'
        '\t\t\t\t"parsec-fbf", "proactived", "duetexpertd", "suggestd",\n'
        '\t\t\t\t"knowledge-agent", "photoanalysisd", "tipsd", "newsd", "bookassetd",\n'
        '\t\t\t\t"networkserviceproxy", "mobileassetd", "PerfPowerServices",\n'
        '\t\t\t\t"findmylocated", "nehelper", "passd", "cryptexd",\n'
        '\t\t\t\t"KaleidoscopePoster", "MauiAUSP", "SiriAUSP",\n'
        '\t\t\t\t"AegirPoster", "CollectionsPoster", "EmojiPosterExtension",\n'
        '\t\t\t\t"GradientPosterExtension", "WeatherPoster",\n'
        '\t\t\t\t"ScreenTimeWidget", "CalendarWidgetExtension", "SleepWidgetExtension",\n'
        '\t\t\t\t"WeatherWidget", "GeneralMapsWidget", "WorldClockWidget",\n'
        '\t\t\t\t"HealthMedicationsWidgetExtension",\n'
        '\t\t\t\t"BooksWidgetExtension", "NewsToday2", "StocksWidget", "TipsWidget",\n'
        '\t\t\t\t"FitnessWidget", "PhotosReliveWidget", "MusicWidgets", "HomeWidget",\n'
        '\t\t\t\t"PodcastsWidget", "RemindersWidgetExtension", "PassbookWidgetsExtension-iPhone",\n'
        '\t\t\t\t"MailWidgetExtension", "FindMyWidgetItems", "FindMyWidgetPeople",\n'
        '\t\t\t\t"ShortcutsWidget", "BatteriesWidget", "MapsWidget",\n'
        '\t\t\t};\n'
        '\t\t\tfor (unsigned i = 0; i < sizeof(bloat) / sizeof(bloat[0]); i++) {\n'
        '\t\t\t\tif (strcmp(base, bloat[i]) == 0) {\n'
        '\t\t\t\t\treturn true;\n'
        '\t\t\t\t}\n'
        '\t\t\t}\n'
        '\t\t}\n'
        '\t}',
        "herolte_gl.c Note 5 stability pruner (BT enabled + extra bloat pruned)",
    )
    replace_exact(
        gl_path,
        "SYSCTL_PROC(_kern, OID_AUTO, notefe_bt, CTLTYPE_INT | CTLFLAG_RW | CTLFLAG_ANYBODY | CTLFLAG_LOCKED,\n"
        '    NULL, 0, notefe_bt_sysctl, "I", "Note FE: Bluetooth (1-2 read only, 3 UART loopback, 4 chip power, 5 HCI version, 6 chip off, 7 + patch, 8 + iOS transport)");',
        "extern bool noblelte_torch_set(unsigned level);\n"
        "extern unsigned noblelte_torch_get(void);\n"
        "static int\n"
        "noblelte_torch_sysctl SYSCTL_HANDLER_ARGS\n"
        "{\n"
        "#pragma unused(oidp, arg1, arg2)\n"
        "\tint value = (int)noblelte_torch_get();\n"
        "\tint error = sysctl_handle_int(oidp, &value, 0, req);\n"
        "\tif (error || req->newptr == USER_ADDR_NULL) {\n"
        "\t\treturn error;\n"
        "\t}\n"
        "\tif (value < 0 || value > 15) {\n"
        "\t\treturn EINVAL;\n"
        "\t}\n"
        "\t(void)noblelte_torch_set((unsigned)value);\n"
        "\treturn 0;\n"
        "}\n\n"
        "SYSCTL_PROC(_kern, OID_AUTO, noblelte_torch, CTLTYPE_INT | CTLFLAG_RW | CTLFLAG_ANYBODY | CTLFLAG_LOCKED,\n"
        '    NULL, 0, noblelte_torch_sysctl, "I", "Note 5: rear LED torch 0..15");\n\n'
        "SYSCTL_PROC(_kern, OID_AUTO, notefe_bt, CTLTYPE_INT | CTLFLAG_RW | CTLFLAG_ANYBODY | CTLFLAG_LOCKED,\n"
        '    NULL, 0, notefe_bt_sysctl, "I", "Note 5: Bluetooth (1-2 read only, 3 UART loopback, 4 chip power, 5 HCI version, 6 chip off, 7 + patch, 8 + iOS transport)");',
        "herolte_gl.c add sysctl kern.noblelte_torch",
    )
    replace_exact(
        gl_path,
        "static uint64_t\n"
        "notefe_bt_rate(vm_offset_t top)",
        "static uint64_t\n"
        "notefe_bt_rate(vm_offset_t top)\n"
        "{\n"
        "\t(void)top;\n"
        "\treturn 24000000ull;\n"
        "}\n\n"
        "__attribute__((unused)) static uint64_t\n"
        "notefe_bt_rate_unused(vm_offset_t top)",
        "herolte_gl.c Note 5 24 MHz AUD UART notefe_bt_rate",
    )
    replace_exact(
        gl_path,
        "static void\n"
        "notefe_bt_up(int level, vm_offset_t top, vm_offset_t pins, vm_offset_t pins_i, vm_offset_t uart)\n"
        "{\n"
        "\tif (level == 6) {\n"
        "\t\tnotefe_pin(pins, 0x60, 7, 1, -1, 0);\n"
        '\t\tprintf("NOTEFE BT: BT_REG_ON low (chip off)\\n");\n'
        "\t\treturn;\n"
        "\t}\n"
        "\tuint64_t rate = notefe_bt_rate(top);\n"
        "\tif (rate < 1843200 || rate > 1000000000ull) {\n"
        '\t\tprintf("NOTEFE BT: clock rate %llu Hz unusable, stopping\\n", rate);\n'
        "\t\treturn;\n"
        "\t}\n"
        "\tfor (unsigned pin = 0; pin < 4; pin++) {\n"
        "\t\tnotefe_pin(pins, 0x00, pin, 2, 3, -1);\n"
        "\t}",
        "static void\n"
        "notefe_bt_up(int level, vm_offset_t top, vm_offset_t pins, vm_offset_t pins_i, vm_offset_t uart)\n"
        "{\n"
        "\tstatic vm_offset_t pins_f;\n"
        "\tif (!pins_f) {\n"
        "\t\tpins_f = ml_io_map(0x14870000u, 0x1000); /* Note 5 BT_EN: gpf4-1 */\n"
        "\t}\n"
        "\tif (!pins_f) {\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tif (level == 6) {\n"
        "\t\tnotefe_pin(pins_f, 0xa0, 1, 1, -1, 0);\n"
        '\t\tprintf("NOTEFE BT: BT_EN low (chip off)\\n");\n'
        "\t\treturn;\n"
        "\t}\n"
        "\tuint64_t rate = notefe_bt_rate(top); /* Note 5 CMU_AUD fin_pll = 24 MHz */\n"
        "\tfor (unsigned pin = 0; pin < 4; pin++) {\n"
        "\t\tnotefe_pin(pins, 0x20, pin, 2, 3, -1); /* Note 5 gpz1-0..3 uart-bt-active */\n"
        "\t}",
        "herolte_gl.c Note 5 AUD UART pins & 24 MHz rate",
    )
    replace_exact(
        gl_path,
        "\tnotefe_pin(pins_i, 0x20, 3, 1, -1, 1);          /* BT_WAKE output high */\n"
        "\tnotefe_pin(pins, 0x60, 7, 1, -1, 0);            /* BT_REG_ON output low */\n"
        "\tdelay(10000);\n"
        "\tnotefe_pin(pins, 0x60, 7, -1, -1, 1);           /* BT_REG_ON high */\n"
        "\tdelay(100000);\n"
        "\tnotefe_wr(uart, 0x0c, 1u << 4);                 /* UMCON: auto RTS/CTS */\n"
        '\tprintf("NOTEFE BT: chip powered: BT_REG_ON dat %#x, UMSTAT %#x (bit 0 = CTS)\\n", notefe_rd(pins, 0x64),\n'
        "\t    notefe_rd(uart, 0x1c));",
        "\tnotefe_pin(pins_i, 0x60, 4, 1, -1, 1);          /* Note 5 BT_WAKE gpr3-4 output high */\n"
        "\tnotefe_pin(pins_f, 0xa0, 1, 1, -1, 0);          /* Note 5 BT_EN gpf4-1 output low */\n"
        "\tdelay(10000);\n"
        "\tnotefe_pin(pins_f, 0xa0, 1, -1, -1, 1);         /* Note 5 BT_EN high */\n"
        "\tdelay(150000);\n"
        "\tnotefe_wr(uart, 0x0c, 1u << 4);                 /* UMCON: auto RTS/CTS */\n"
        '\tprintf("NOTEFE BT: Note 5 chip powered: BT_EN dat %#x, UMSTAT %#x (bit 0 = CTS)\\n", notefe_rd(pins_f, 0xa4),\n'
        "\t    notefe_rd(uart, 0x1c));",
        "herolte_gl.c Note 5 BT_EN gpf4-1 & BT_WAKE gpr3-4 power-on",
    )
    replace_exact(
        gl_path,
        "static void\n"
        "notefe_bt_probe(int level)\n"
        "{\n"
        "\tstatic vm_offset_t top, peric1, pins, pins_i, alive, uart;\n"
        "\tif (!top) {\n"
        "\t\ttop = ml_io_map(0x10570000u, 0x1000);\n"
        "\t\tperic1 = ml_io_map(0x14c80000u, 0x3000);\n"
        "\t\tpins = ml_io_map(0x14cc0000u, 0x1000);\n"
        "\t\tpins_i = ml_io_map(0x10e60000u, 0x1000);\n"
        "\t\talive = ml_io_map(0x10580000u, 0x1000);\n"
        "\t\tuart = ml_io_map(0x14c20000u, 0x1000);\n"
        "\t}\n"
        "\tif (!top || !peric1 || !pins || !pins_i || !alive || !uart) {\n"
        '\t\tprintf("NOTEFE BT: map failed\\n");\n'
        "\t\treturn;\n"
        "\t}\n"
        "\tuint32_t pclk = notefe_rd(peric1, 0x800), sclk = notefe_rd(peric1, 0x860);\n"
        '\tprintf("NOTEFE BT: TOP uart1 mux %#x div %#x enable %#x\\n", notefe_rd(top, 0x354), notefe_rd(top, 0x4b4),\n'
        "\t    notefe_rd(top, 0x960));\n"
        '\tprintf("NOTEFE BT: PERIC1 mux_user %#x aclk66_user %#x val %#x (pclk_uart1 %u) sclk %#x man %#x %#x qstate %#x\\n",\n'
        "\t    notefe_rd(peric1, 0x224), notefe_rd(peric1, 0x200), pclk, (pclk >> 13) & 1, sclk, notefe_rd(peric1, 0x1800),\n"
        "\t    notefe_rd(peric1, 0x1860), notefe_rd(peric1, 0x2424));\n"
        '\tnotefe_bt_bank("gpe0 (uart1 rx/tx/rts/cts)", pins, 0x00, 0);\n'
        '\tnotefe_bt_bank("gpj1 (BT_REG_ON)", pins, 0x60, 7);\n'
        '\tnotefe_bt_bank("gpi2 (BT_WAKE)", pins_i, 0x20, 3);\n'
        '\tnotefe_bt_bank("gpa2 (BT_HOST_WAKE)", alive, 0x40, 3);\n'
        "\tif (level < 2) {\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tif (!((pclk >> 13) & 1) || !(sclk & 1)) {\n"
        '\t\tprintf("NOTEFE BT: uart1 clocks off, registers not read\\n");\n'
        "\t\treturn;\n"
        "\t}",
        "static void\n"
        "notefe_bt_probe(int level)\n"
        "{\n"
        "\tstatic vm_offset_t pmu, aud, lpass, pins, pins_i, pins_f, alive, uart;\n"
        "\tif (!pmu) {\n"
        "\t\tpmu = ml_io_map(0x105c0000u, 0x5000);\n"
        "\t\taud = ml_io_map(0x114c0000u, 0x1000);\n"
        "\t\tlpass = ml_io_map(0x11400000u, 0x1000);\n"
        "\t\tpins = ml_io_map(0x114b0000u, 0x1000);\n"
        "\t\tpins_i = ml_io_map(0x15690000u, 0x1000);\n"
        "\t\tpins_f = ml_io_map(0x14870000u, 0x1000);\n"
        "\t\talive = ml_io_map(0x10580000u, 0x1000);\n"
        "\t\tuart = ml_io_map(0x11460000u, 0x1000);\n"
        "\t}\n"
        "\tif (!pmu || !aud || !lpass || !pins || !pins_i || !pins_f || !alive || !uart) {\n"
        '\t\tprintf("NOTEFE BT: map failed\\n");\n'
        "\t\treturn;\n"
        "\t}\n"
        "\tnotefe_wr(pmu, 0x4000u, 0xfu);\n"
        "\tfor (unsigned i = 0; i < 1000 && (notefe_rd(pmu, 0x4004u) & 0xfu) != 0xfu; i++) {\n"
        "\t\tdelay(10);\n"
        "\t}\n"
        "\tnotefe_wr(pmu, 0x3028u, 1u << 28);\n"
        "\t/* Note 5 CMU_AUD: ungate clocks, select 24 MHz fin_pll (bit 20 = 0), zero UART dividers */\n"
        "\tnotefe_wr(aud, 0x200u, notefe_rd(aud, 0x200u) & ~(1u << 20));\n"
        "\tnotefe_wr(aud, 0x604u, notefe_rd(aud, 0x604u) & ~((0xfu << 24) | (0xfu << 12)));\n"
        "\tnotefe_wr(aud, 0x800u, 0xffffffffu);\n"
        "\tnotefe_wr(aud, 0x900u, 0xffffffffu);\n"
        "\tnotefe_wr(aud, 0xa00u, 0xffffffffu);\n"
        "\tdelay(50);\n"
        "\t/* LPASS_CORE_SW_RESET (+0x08): unreset UART (bit 10) + MEM/DMA */\n"
        "\tnotefe_wr(lpass, 0x08u, notefe_rd(lpass, 0x08u) | (1u << 10) | (1u << 1) | (1u << 0));\n"
        '\tprintf("NOTEFE BT: Note 5 AUD stat=%#x lpass_rst=%#x cmu mux=%#x div1=%#x\\n",\n'
        "\t    notefe_rd(pmu, 0x4004u), notefe_rd(lpass, 0x08u), notefe_rd(aud, 0x200u), notefe_rd(aud, 0x604u));\n"
        "\t{\n"
        "\t\textern bool noblelte_s2mps15_enable_bt_clk32k(void);\n"
        "\t\t(void)noblelte_s2mps15_enable_bt_clk32k();\n"
        "\t}\n"
        '\tnotefe_bt_bank("gpz1 (aud uart)", pins, 0x20, 0);\n'
        '\tnotefe_bt_bank("gpf4 (BT_EN)", pins_f, 0xa0, 1);\n'
        '\tnotefe_bt_bank("gpr3 (BT_WAKE)", pins_i, 0x60, 4);\n'
        '\tnotefe_bt_bank("gpa2 (BT_HOST_WAKE)", alive, 0x40, 1);\n'
        "\tif (level < 2) {\n"
        "\t\treturn;\n"
        "\t}\n"
        "\tvm_offset_t top = 0;",
        "herolte_gl.c Note 5 notefe_bt_probe AUD UART 0x11460000",
    )

    # 11. Note 5 Speaker Audio (WM1840 + MAX98505 + Exynos 7420 I2S0 + /dev/hakios-audio @ 24 MHz)
    aud_tbl = xnu_dir / "bsd/dev/herolte_audio_table.h"
    assert aud_tbl.exists(), f"missing {aud_tbl}"
    aud_tbl.write_text(NOBLELTE_AUDIO_TABLE_H, encoding="utf-8")
    print("OK [herolte_audio_table.h Note 5 WM1840 + MAX98505] -> herolte_audio_table.h")

    gpu_text_aud = gpu_path.read_text(encoding="utf-8")
    aud_pat = re.compile(
        r"/\*\s*\n \* Boot-arg heroaudio=1: the first step to sound.*?/\*\s*\n \* What the memory and the buses run at,",
        re.MULTILINE | re.DOTALL,
    )
    ma = aud_pat.search(gpu_text_aud)
    assert ma is not None, "could not locate S7 heroaudio block in bsd/dev/herolte_gpu.c"
    gpu_text_aud = gpu_text_aud[: ma.start()] + NOBLELTE_AUDIO_BLOCK + "/*\n * What the memory and the buses run at," + gpu_text_aud[ma.end() :]
    gpu_path.write_text(gpu_text_aud, encoding="utf-8")
    print("OK [herolte_gpu.c Note 5 WM1840 + MAX98505 + I2S0 audio driver] -> herolte_gpu.c")

    # 12. Allow @rpath/@executable_path/@loader_path expansion in sweet_amfi_dyld_syscall
    # Without AMFI_DYLD_OUTPUT_ALLOW_AT_PATH (1<<0), dyld refuses @rpath frameworks for
    # third-party apps (e.g. WhatsApp Business: @rpath/SharedModules.framework/SharedModules).
    replace_exact(
        xnu_dir / "bsd/kern/sweet_amfi.c",
        '\tif (call != 90 || (flags = herolte_gl_dyld_flags()) == 0) {\n'
        '\t\treturn ENOPOLICY;\n'
        '\t}\n'
        '\tif (copyin(arg, &args, sizeof(args)) != 0) {\n'
        '\t\treturn EFAULT;\n'
        '\t}\n'
        '\tprintf("SWEET AMFI: dyld policy for pid %d: input 0x%llx -> 0x%llx\\n",\n'
        '\t    proc_selfpid(), args.input_flags, flags);\n'
        '\treturn copyout(&flags, (user_addr_t)args.output, sizeof(flags));',
        '\tif (call != 90) {\n'
        '\t\treturn ENOPOLICY;\n'
        '\t}\n'
        '\tflags = herolte_gl_dyld_flags();\n'
        '\tbool is_hgl = (flags != 0);\n'
        '\tif (!is_hgl) {\n'
        '\t\t/* Allow @rpath/@executable_path/@loader_path + fallback paths for all apps */\n'
        '\t\tflags = (1ull << 0) | (1ull << 3);\n'
        '\t}\n'
        '\tif (copyin(arg, &args, sizeof(args)) != 0) {\n'
        '\t\treturn EFAULT;\n'
        '\t}\n'
        '\tif (is_hgl) {\n'
        '\t\tprintf("SWEET AMFI: dyld policy for pid %d: input 0x%llx -> 0x%llx\\n",\n'
        '\t\t    proc_selfpid(), args.input_flags, flags);\n'
        '\t}\n'
        '\treturn copyout(&flags, (user_addr_t)args.output, sizeof(flags));',
        "sweet_amfi.c allow @rpath expansion for all apps",
    )
    print("ALL NOBLELTE (Exynos 7420) XNU PATCHES APPLIED CLEANLY!")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} <path-to-xnu-source-dir>")
    patch_xnu(Path(sys.argv[1]))
