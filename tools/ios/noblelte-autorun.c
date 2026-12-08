/*
 * noblelte-autorun: lightweight Note 5 (SM-N920L) iOS 16 stability & audio setup.
 * Run as root at boot by com.herolte.autorun (/private/var/herolte/autorun).
 *
 *   1. Moves BTAudioHALPlugin.driver out of HAL/ (stops mediaserverd crash loop & CPU burn).
 *   2. Installs /private/var/herolte/audio/HakiosAudio + Info.plist into
 *      /System/Library/Audio/Plug-Ins/HAL/HakiosAudio.driver/.
 *   3. Writes /private/var/db/com.apple.xpc.launchd/disabled.plist for non-hardware daemons.
 *   4. Enables Reduce Transparency (EnhancedBackgroundContrastEnabled) for smoother CPU UI.
 *   5. Restarts mediaserverd once if HAL plug-ins just changed so audio works on first boot.
 */
#include <CoreFoundation/CoreFoundation.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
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
		"com.apple.bluetoothd",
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
		"com.apple.searchpartyd",
		"com.apple.remotepairingdeviced",
		"com.apple.atc",
		"com.apple.destinationd",
		"com.apple.wifi.analyticsd",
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
enable_reduce_transparency(void)
{
	CFPreferencesSetValue(CFSTR("EnhancedBackgroundContrastEnabled"), kCFBooleanTrue,
	    CFSTR("com.apple.Accessibility"), CFSTR("mobile"), kCFPreferencesAnyHost);
	(void)CFPreferencesSynchronize(CFSTR("com.apple.Accessibility"), CFSTR("mobile"), kCFPreferencesAnyHost);
	say("noblelte-autorun: enabled Reduce Transparency\n");
}

static void
restart_mediaserverd(void)
{
	int pids[512];
	int nbytes = proc_listallpids(pids, (int)sizeof(pids));
	int count = nbytes > 0 ? nbytes / (int)sizeof(int) : 0;
	for (int i = 0; i < count && i < 512; i++) {
		char name[64];
		memset(name, 0, sizeof(name));
		if (pids[i] > 1 && proc_name(pids[i], name, (uint32_t)sizeof(name)) > 0 &&
		    strcmp(name, "mediaserverd") == 0) {
			(void)kill(pids[i], SIGTERM);
			say("noblelte-autorun: restarted mediaserverd pid=%d\n", pids[i]);
		}
	}
}

int
main(void)
{
	say("noblelte-autorun: starting\n");
	int hal_changed = 0;
	hal_changed |= disable_bt_audio();
	hal_changed |= install_audio_plugin();
	write_disabled_jobs();
	enable_reduce_transparency();
	if (hal_changed) {
		sleep(2);
		restart_mediaserverd();
	}
	say("noblelte-autorun: done (hal_changed=%d)\n", hal_changed);
	return 0;
}
