use anyhow::{Context, Result};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::{
    atomic::{AtomicBool, AtomicU64, Ordering},
    Arc,
};
use std::thread;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use v4l::buffer::Type;
use v4l::io::mmap::Stream;
use v4l::io::traits::CaptureStream;
use v4l::video::Capture;
use v4l::{Device, FourCC};

pub struct HdmiCaptureConfig {
    pub device: String,
    pub output_dir: PathBuf,
    pub interval_secs: u64,
    pub width: u32,
    pub height: u32,
}

impl Default for HdmiCaptureConfig {
    fn default() -> Self {
        HdmiCaptureConfig {
            device: "/dev/video0".to_string(),
            output_dir: PathBuf::from("hdmi_frames"),
            interval_secs: 5,
            width: 1920,
            height: 1080,
        }
    }
}

pub struct HdmiCapture {
    running: Arc<AtomicBool>,
    frame_count: Arc<AtomicU64>,
}

impl HdmiCapture {
    /// Start HDMI frame capture in a background thread.
    pub fn start(config: HdmiCaptureConfig) -> Result<Self> {
        fs::create_dir_all(&config.output_dir)
            .context("Failed to create HDMI capture output directory")?;

        let running = Arc::new(AtomicBool::new(true));
        let frame_count = Arc::new(AtomicU64::new(0));

        let running_bg = Arc::clone(&running);
        let frame_count_bg = Arc::clone(&frame_count);

        thread::Builder::new()
            .name("hdmi-capture".to_string())
            .spawn(move || {
                let interval = Duration::from_secs(config.interval_secs);
                if let Err(e) =
                    capture_loop(&config, interval, &running_bg, &frame_count_bg)
                {
                    eprintln!("[HDMI] Capture error: {e}");
                }
                running_bg.store(false, Ordering::Relaxed);
            })
            .context("Failed to spawn HDMI capture thread")?;

        Ok(HdmiCapture {
            running,
            frame_count,
        })
    }

    /// Signal the capture thread to stop.
    pub fn stop(&self) {
        self.running.store(false, Ordering::Relaxed);
    }

    pub fn frame_count(&self) -> u64 {
        self.frame_count.load(Ordering::Relaxed)
    }

    pub fn is_running(&self) -> bool {
        self.running.load(Ordering::Relaxed)
    }
}

fn capture_loop(
    config: &HdmiCaptureConfig,
    interval: Duration,
    running: &AtomicBool,
    frame_count: &AtomicU64,
) -> Result<()> {
    let dev = Device::with_path(&config.device)
        .with_context(|| format!("Failed to open V4L2 device '{}'", config.device))?;

    // Prefer MJPEG: frames can be written to disk as-is without conversion.
    let formats = dev.enum_formats().unwrap_or_default();
    let use_mjpeg = formats.iter().any(|f| f.fourcc == FourCC::new(b"MJPG"));

    let mut fmt = dev.format().context("Failed to query V4L2 format")?;
    fmt.width = config.width;
    fmt.height = config.height;
    if use_mjpeg {
        fmt.fourcc = FourCC::new(b"MJPG");
    }
    let fmt = dev.set_format(&fmt).context("Failed to configure V4L2 format")?;

    let is_mjpeg = fmt.fourcc == FourCC::new(b"MJPG");

    let mut stream =
        Stream::with_buffers(&dev, Type::VideoCapture, 4).context("Failed to open V4L2 stream")?;

    let mut last_save: Option<std::time::Instant> = None;

    while running.load(Ordering::Relaxed) {
        let (buf, _meta) = stream.next().context("Failed to read V4L2 frame")?;

        let should_save = last_save.map_or(true, |t| t.elapsed() >= interval);
        if !should_save {
            continue;
        }

        let idx = frame_count.fetch_add(1, Ordering::Relaxed);
        let ts = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs();

        let filename = if is_mjpeg {
            format!("hdmi_{idx:06}_{ts}.jpg")
        } else {
            format!("hdmi_{idx:06}_{ts}_{}x{}.yuv", fmt.width, fmt.height)
        };

        let dest = config.output_dir.join(filename);
        fs::write(&dest, buf)
            .with_context(|| format!("Failed to save frame to '{}'", dest.display()))?;

        last_save = Some(std::time::Instant::now());
    }

    Ok(())
}

/// Return paths of V4L2 video devices present on the system.
pub fn list_capture_devices() -> Vec<String> {
    (0..=9)
        .map(|i| format!("/dev/video{i}"))
        .filter(|p| Path::new(p).exists())
        .collect()
}
