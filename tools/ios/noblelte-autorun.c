/*
 * noblelte-autorun: Note 5 (SM-N920L) iOS 16 stability, audio, 15s lock & BT setup.
 * Run as root at boot by com.herolte.autorun (/private/var/herolte/autorun).
 */
#include <CoreFoundation/CoreFoundation.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <unistd.h>

extern int proc_listallpids(void *buffer, int buffersize);
extern int proc_name(int pid, void *buffer, uint32_t buffersize);

#define DROP_DIR "/private/var/herolte/"

static void
say(const char *fmt, ...)
{
	char buf[200];
	va_list ap;
	va_start(ap, fmt);
	vsnprintf(buf, sizeof(buf), fmt, ap);
	va_end(ap);

	int fd = open("/dev/hakios-audio", O_WRONLY);
	if (fd >= 0) {
		(void)ioctl(fd, _IOW('r', 2, char[200]), buf);
		close(fd);
	}
	FILE *f = fopen(DROP_DIR "autorun.log", "a");
	if (f) {
		fputs(buf, f);
		fclose(f);
	}
}

static int
copy_file(const char *from, const char *to, mode_t mode)
{
	char buf[32768];
	int in = open(from, O_RDONLY);
	if (in < 0) {
		return -1;
	}
	int out = open(to, O_WRONLY | O_CREAT | O_TRUNC, mode);
	if (out < 0) {
		close(in);
		return -1;
	}
	ssize_t n;
	int err = 0;
	while ((n = read(in, buf, sizeof(buf))) > 0) {
		if (write(out, buf, (size_t)n) != n) {
			err = -1;
			break;
		}
	}
	(void)fchmod(out, mode);
	close(out);
	close(in);
	return err;
}

static int
disable_bt_audio(void)
{
	const char *from = "/System/Library/Audio/Plug-Ins/HAL/BTAudioHALPlugin.driver";
	if (access(from, F_OK) != 0) {
		return 0;
	}
	(void)mkdir("/System/Library/Audio/Plug-Ins/HAL.disabled", 0755);
	int rc = rename(from, "/System/Library/Audio/Plug-Ins/HAL.disabled/BTAudioHALPlugin.driver");
	say("noblelte-autorun: moved BTAudioHALPlugin.driver rc=%d errno=%d\n", rc, rc ? errno : 0);
	return rc == 0 ? 1 : 0;
}

static int
install_audio_plugin(void)
{
	const char *src_bin = DROP_DIR "audio/HakiosAudio";
	const char *src_plist = DROP_DIR "audio/Info.plist";
	const char *dst_dir = "/System/Library/Audio/Plug-Ins/HAL/HakiosAudio.driver";
	const char *dst_bin = "/System/Library/Audio/Plug-Ins/HAL/HakiosAudio.driver/HakiosAudio";
	const char *dst_plist = "/System/Library/Audio/Plug-Ins/HAL/HakiosAudio.driver/Info.plist";
	struct stat s_in, s_out;

	if (stat(src_bin, &s_in) != 0) {
		say("noblelte-autorun: no %s in drop zone\n", src_bin);
		return 0;
	}
	if (stat(dst_bin, &s_out) == 0 && s_out.st_size == s_in.st_size && s_out.st_mtime >= s_in.st_mtime &&
	    access(dst_plist, F_OK) == 0) {
		say("noblelte-autorun: HakiosAudio.driver already up to date (%lld B)\n", (long long)s_out.st_size);
		return 0;
	}
	(void)mkdir(dst_dir, 0755);
	int r1 = copy_file(src_bin, dst_bin, 0755);
	int r2 = copy_file(src_plist, dst_plist, 0644);
	say("noblelte-autorun: installed HakiosAudio.driver bin=%d plist=%d (%lld B)\n",
	    r1, r2, (long long)s_in.st_size);
	return (r1 == 0 && r2 == 0) ? 1 : 0;
}

static void
write_disabled_jobs(void)
{
	static const char *const jobs[] = {
		"com.apple.ReportCrash",
		"com.apple.analyticsd",
		"com.apple.aggregated",
		"com.apple.homed",
		"com.apple.cloudd",
		"com.apple.searchd",
		"com.apple.voicemail.vmd",
		"com.apple.fairplayd.H2",
		"com.apple.healthd",
		"com.apple.remindd",
		"com.apple.email.maild",
		"com.apple.siriinferenced",
		"com.apple.siriknowledged",
		"com.apple.siriactionsd",
		"com.apple.assistantd",
		"com.apple.financed",
		"com.apple.fitcore",
		"com.apple.fitnesscoachingd",
		"com.apple.triald",
		"com.apple.mediaanalysisd",
		"com.apple.itunescloudd",
		"com.apple.Maps.mapspushd",
		"com.apple.navd",
		"com.apple.ap.adprivacyd",
		"com.apple.ap.promotedcontentd",
		"com.apple.amsengagementd",
		"com.apple.watchlistd",
		"com.apple.icloud.searchpartyd",
		"com.apple.dt.remotepairingdeviced",
		"com.apple.atc",
		"com.apple.maps.destinationd",
		"com.apple.wifianalyticsd",
		"com.apple.osanalytics.osanalyticshelper",
		"com.apple.wifip2pd",
		"com.apple.awdd",
		"com.apple.proactived",
		"com.apple.duetexpertd",
		"com.apple.suggestd",
		"com.apple.knowledge-agent",
		"com.apple.photoanalysisd",
		"com.apple.tipsd",
		"com.apple.newsd",
		"com.apple.bookassetd",
		"com.apple.networkserviceproxy",
		"com.apple.mobileassetd",
		"com.apple.PerfPowerServices",
		"com.apple.findmylocated",
		"com.apple.nehelper",
		"com.apple.passd",
		"com.apple.cryptexd",
		"com.apple.coreduetd",
		"com.apple.biomed",
		"com.apple.dasd",
		"com.apple.chronod",
		"com.apple.identityservicesd",
		"com.apple.contextstored",
	};
	(void)mkdir("/private/var/db/com.apple.xpc.launchd", 0755);
	FILE *f = fopen("/private/var/db/com.apple.xpc.launchd/disabled.plist", "w");
	if (!f) {
		say("noblelte-autorun: failed to write disabled.plist errno=%d\n", errno);
		return;
	}
	fputs("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<plist version=\"1.0\">\n<dict>\n", f);
	for (size_t i = 0; i < sizeof(jobs) / sizeof(jobs[0]); i++) {
		fprintf(f, "\t<key>%s</key>\n\t<true/>\n", jobs[i]);
	}
	fputs("</dict>\n</plist>\n", f);
	fclose(f);
	say("noblelte-autorun: wrote %zu disabled launchd jobs\n", sizeof(jobs) / sizeof(jobs[0]));
}

static void
configure_ui_and_autolock(void)
{
	int secs = 15;
	int dark = 2;
	CFNumberRef n15 = CFNumberCreate(kCFAllocatorDefault, kCFNumberIntType, &secs);
	CFNumberRef n2 = CFNumberCreate(kCFAllocatorDefault, kCFNumberIntType, &dark);

	/* Reduce Transparency + Reduce Motion for much smoother CPU-rendered UI */
	CFPreferencesSetValue(CFSTR("EnhancedBackgroundContrastEnabled"), kCFBooleanTrue,
	    CFSTR("com.apple.Accessibility"), CFSTR("mobile"), kCFPreferencesAnyHost);
	CFPreferencesSetValue(CFSTR("EnhanceBackgroundContrastEnabled"), kCFBooleanTrue,
	    CFSTR("com.apple.Accessibility"), CFSTR("mobile"), kCFPreferencesAnyHost);
	CFPreferencesSetValue(CFSTR("ReduceMotionEnabled"), kCFBooleanTrue,
	    CFSTR("com.apple.Accessibility"), CFSTR("mobile"), kCFPreferencesAnyHost);
	(void)CFPreferencesSynchronize(CFSTR("com.apple.Accessibility"), CFSTR("mobile"), kCFPreferencesAnyHost);

	/* Dark Mode + dark AMOLED wallpaper appearance */
	CFPreferencesSetValue(CFSTR("AppleInterfaceStyle"), CFSTR("Dark"),
	    kCFPreferencesAnyApplication, CFSTR("mobile"), kCFPreferencesAnyHost);
	(void)CFPreferencesSynchronize(kCFPreferencesAnyApplication, CFSTR("mobile"), kCFPreferencesAnyHost);
	if (n2) {
		CFPreferencesSetValue(CFSTR("UIUserInterfaceStyle"), n2,
		    CFSTR("com.apple.uikitservices"), CFSTR("mobile"), kCFPreferencesAnyHost);
		CFPreferencesSetValue(CFSTR("UIUserInterfaceStyleMode"), n2,
		    CFSTR("com.apple.uikitservices"), CFSTR("mobile"), kCFPreferencesAnyHost);
		(void)CFPreferencesSynchronize(CFSTR("com.apple.uikitservices"), CFSTR("mobile"), kCFPreferencesAnyHost);
		CFPreferencesSetValue(CFSTR("UIUserInterfaceStyle"), n2,
		    CFSTR("com.apple.UIKit"), CFSTR("mobile"), kCFPreferencesAnyHost);
		(void)CFPreferencesSynchronize(CFSTR("com.apple.UIKit"), CFSTR("mobile"), kCFPreferencesAnyHost);
		CFRelease(n2);
	}

	if (n15) {
		CFPreferencesSetValue(CFSTR("SBAutoLockTime"), n15,
		    CFSTR("com.apple.springboard"), CFSTR("mobile"), kCFPreferencesAnyHost);
		CFPreferencesSetValue(CFSTR("SBDarkModeEnabled"), kCFBooleanTrue,
		    CFSTR("com.apple.springboard"), CFSTR("mobile"), kCFPreferencesAnyHost);
		(void)CFPreferencesSynchronize(CFSTR("com.apple.springboard"), CFSTR("mobile"), kCFPreferencesAnyHost);
		CFRelease(n15);
	}
	say("noblelte-autorun: Dark Mode + Reduce Motion/Transparency on, SBAutoLockTime=15s\n");
}

static void
restart_proc(const char *target)
{
	int pids[512];
	int nbytes = proc_listallpids(pids, (int)sizeof(pids));
	int count = nbytes > 0 ? nbytes / (int)sizeof(int) : 0;
	for (int i = 0; i < count && i < 512; i++) {
		char name[64];
		memset(name, 0, sizeof(name));
		if (pids[i] > 1 && proc_name(pids[i], name, (uint32_t)sizeof(name)) > 0 &&
		    strcmp(name, target) == 0) {
			(void)kill(pids[i], SIGTERM);
			say("noblelte-autorun: restarted %s pid=%d\n", target, pids[i]);
		}
	}
}

static void
init_bluetooth(void)
{
	const char *hcd_path = DROP_DIR "bt/bt.hcd";
	struct stat st;
	if (stat(hcd_path, &st) != 0 || st.st_size < 16 || st.st_size > 262144) {
		say("noblelte-autorun: no BT patch at %s\n", hcd_path);
		return;
	}
	int fd = open(hcd_path, O_RDONLY);
	if (fd < 0) {
		say("noblelte-autorun: open %s failed errno=%d\n", hcd_path, errno);
		return;
	}
	void *buf = malloc((size_t)st.st_size);
	if (!buf) {
		close(fd);
		return;
	}
	ssize_t n = read(fd, buf, (size_t)st.st_size);
	close(fd);
	if (n != (ssize_t)st.st_size) {
		free(buf);
		say("noblelte-autorun: short read on %s\n", hcd_path);
		return;
	}
	int rc_fw = sysctlbyname("kern.notefe_bt_fw", NULL, NULL, buf, (size_t)n);
	free(buf);
	int level = 8;
	int rc_bt = sysctlbyname("kern.notefe_bt", NULL, NULL, &level, sizeof(level));
	say("noblelte-autorun: BT fw=%d bt=8 -> %d (errno=%d)\n", rc_fw, rc_bt, rc_bt ? errno : 0);
	if (rc_bt == 0) {
		sleep(1);
		restart_proc("bluetoothd");
	}
}

int
main(void)
{
	say("noblelte-autorun: starting (v7.3)\n");
	int hal_changed = 0;
	hal_changed |= disable_bt_audio();
	hal_changed |= install_audio_plugin();
	write_disabled_jobs();
	configure_ui_and_autolock();
	restart_proc("coreduetd");
	restart_proc("biomed");
	restart_proc("dasd");
	restart_proc("chronod");
	restart_proc("identityservicesd");
	init_bluetooth();
	if (hal_changed) {
		sleep(2);
		restart_proc("mediaserverd");
	}
	say("noblelte-autorun: done (hal_changed=%d)\n", hal_changed);
	return 0;
}
