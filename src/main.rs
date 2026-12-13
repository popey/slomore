use clap::{Arg, Command};
use std::{
    env::{self, VarError},
    io::{self, BufRead, Write},
    process, thread,
    time::Duration,
};

const DEFAULT_LINES_PER_SECOND: f64 = 10.0;

#[derive(Clone, Copy, Debug, PartialEq)]
struct Burst {
    size: usize,
    pause: Duration,
}

fn burst_config(size: Option<usize>, pause: Option<f64>) -> Result<Option<Burst>, &'static str> {
    match (size, pause) {
        (None, None) => Ok(None),
        (Some(size), Some(pause)) => {
            if size == 0 {
                return Err("burst-size / SLOMORE_BURST_SIZE must be greater than 0");
            }
            if !is_positive(pause) {
                return Err("burst-pause / SLOMORE_BURST_PAUSE must be finite and greater than 0");
            }
            let pause = Duration::try_from_secs_f64(pause)
                .map_err(|_| "burst-pause / SLOMORE_BURST_PAUSE is too large")?;
            Ok(Some(Burst { size, pause }))
        }
        _ => Err(
            "burst-size and burst-pause must both be set (via options or environment variables)",
        ),
    }
}

fn stream_lines(
    input: impl BufRead,
    mut output: impl Write,
    delay: Duration,
    mut initial_lines: usize,
    burst: Option<Burst>,
    mut sleep: impl FnMut(Duration),
) -> io::Result<()> {
    let mut burst_lines = 0;
    for line in input.lines() {
        let line = line?;
        // Only pause once another line is available: never add a burst pause at EOF.
        if let Some(burst) = burst {
            if burst_lines == burst.size {
                sleep(burst.pause);
                burst_lines = 0;
            }
        }
        writeln!(output, "{line}")?;
        output.flush()?;
        if initial_lines > 0 {
            initial_lines -= 1;
        } else {
            sleep(delay);
            if burst.is_some() {
                burst_lines += 1;
            }
        }
    }
    Ok(())
}

fn is_positive(value: f64) -> bool {
    value.is_finite() && value > 0.0
}

fn validate_positive(value: f64, name: &str) {
    if !is_positive(value) {
        exit_with_error(&format!("{name} must be greater than 0"));
    }
}

fn compute_delay(lines_per_second: f64, name: &str) -> Duration {
    validate_positive(lines_per_second, name);
    Duration::from_secs_f64(1.0 / lines_per_second)
}

fn default_delay() -> Duration {
    compute_delay(DEFAULT_LINES_PER_SECOND, "lines-per-second")
}

fn parse_env_f64(name: &str) -> Option<f64> {
    parse_env_value(name, "number")
}

fn parse_env_usize(name: &str) -> Option<usize> {
    parse_env_value(name, "whole number")
}

fn parse_env_value<T>(name: &str, expected: &str) -> Option<T>
where
    T: std::str::FromStr,
{
    match env::var(name) {
        Ok(value) => match value.parse::<T>() {
            Ok(parsed) => Some(parsed),
            Err(_) => exit_with_error(&format!("{name} must be a valid {expected}")),
        },
        Err(VarError::NotPresent) => None,
        Err(_) => exit_with_error(&format!("{name} contains invalid Unicode")),
    }
}

fn exit_with_error(message: &str) -> ! {
    eprintln!("Error: {message}");
    process::exit(1);
}

fn main() {
    // Set up command-line arguments using Clap
    let matches = Command::new("slomore")
        .version(option_env!("SLOMORE_BUILD_VERSION").unwrap_or(env!("CARGO_PKG_VERSION")))
        .author("Your Name <your.email@example.com>")
        .about("A custom pager that outputs lines with a delay, allowing control over pacing.")
        .arg(
            Arg::new("seconds_per_line")
                .short('s')
                .long("seconds-per-line")
                .value_name("SECONDS")
                .value_parser(clap::value_parser!(f64))
                .conflicts_with("lines_per_second")
                .help("Set delay in seconds between lines. Must be greater than 0."),
        )
        .arg(
            Arg::new("lines_per_second")
                .short('l')
                .long("lines-per-second")
                .value_name("LINES")
                .value_parser(clap::value_parser!(f64))
                .conflicts_with("seconds_per_line")
                .help("Set the number of lines to display per second. Must be greater than 0."),
        )
        .arg(
            Arg::new("initial_lines")
                .short('i')
                .long("initial-lines")
                .value_name("LINES")
                .value_parser(clap::value_parser!(usize))
                .help("Set the number of initial lines to display without delay."),
        )
        .arg(
            Arg::new("burst_size")
                .long("burst-size")
                .value_name("LINES")
                .value_parser(clap::value_parser!(usize))
                .help("Set lines per burst. Must be greater than 0; requires burst-pause."),
        )
        .arg(
            Arg::new("burst_pause")
                .long("burst-pause")
                .value_name("SECONDS")
                .value_parser(clap::value_parser!(f64))
                .help("Set extra pause between bursts in seconds. Must be greater than 0; requires burst-size."),
        )
        .get_matches();

    // Determine delay, prioritizing command-line options, then environment variables, then default
    let delay = if let Some(seconds_per_line) = matches.get_one::<f64>("seconds_per_line") {
        validate_positive(*seconds_per_line, "seconds-per-line");
        Duration::from_secs_f64(*seconds_per_line)
    } else if let Some(lines_per_second) = matches.get_one::<f64>("lines_per_second") {
        compute_delay(*lines_per_second, "lines-per-second")
    } else if let Some(seconds) = parse_env_f64("SLOMORE_SECONDS_PER_LINE") {
        validate_positive(seconds, "SLOMORE_SECONDS_PER_LINE");
        Duration::from_secs_f64(seconds)
    } else if let Some(lines) = parse_env_f64("SLOMORE_LINES_PER_SECOND") {
        compute_delay(lines, "SLOMORE_LINES_PER_SECOND")
    } else {
        default_delay()
    };

    // Determine how many lines to show immediately before applying the delay
    let initial_lines = matches
        .get_one::<usize>("initial_lines")
        .copied()
        .or_else(|| parse_env_usize("SLOMORE_INITIAL_LINES"))
        .unwrap_or_default();

    let burst_size = matches
        .get_one::<usize>("burst_size")
        .copied()
        .or_else(|| parse_env_usize("SLOMORE_BURST_SIZE"));
    let burst_pause = matches
        .get_one::<f64>("burst_pause")
        .copied()
        .or_else(|| parse_env_f64("SLOMORE_BURST_PAUSE"));
    let burst = burst_config(burst_size, burst_pause).unwrap_or_else(|err| exit_with_error(err));

    // Read from stdin and output with delay
    let stdin = io::stdin();
    let stdout = io::stdout();
    stream_lines(
        stdin.lock(),
        stdout.lock(),
        delay,
        initial_lines,
        burst,
        thread::sleep,
    )
    .unwrap_or_else(|err| exit_with_error(&err.to_string()));
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{cell::RefCell, rc::Rc};

    #[test]
    fn burst_configuration_requires_a_positive_pair() {
        assert_eq!(burst_config(None, None), Ok(None));
        assert_eq!(
            burst_config(Some(3), Some(1.0)),
            Ok(Some(Burst {
                size: 3,
                pause: Duration::from_secs(1)
            }))
        );
        assert!(burst_config(Some(3), None).is_err());
        assert!(burst_config(None, Some(1.0)).is_err());
        assert!(burst_config(Some(0), Some(1.0)).is_err());
        for pause in [0.0, -1.0, f64::NAN, f64::INFINITY, f64::MAX] {
            assert!(burst_config(Some(3), Some(pause)).is_err());
        }
    }

    #[derive(Clone, Default)]
    struct RecordingWriter(Rc<RefCell<Vec<u8>>>);

    impl Write for RecordingWriter {
        fn write(&mut self, bytes: &[u8]) -> io::Result<usize> {
            self.0.borrow_mut().extend_from_slice(bytes);
            Ok(bytes.len())
        }

        fn flush(&mut self) -> io::Result<()> {
            Ok(())
        }
    }

    fn recording(input: &str, initial: usize, burst: Option<Burst>) -> Vec<(usize, u64)> {
        let output = RecordingWriter::default();
        let mut sleeps = Vec::new();
        stream_lines(
            input.as_bytes(),
            output.clone(),
            Duration::from_millis(250),
            initial,
            burst,
            |delay| {
                let lines = output
                    .0
                    .borrow()
                    .iter()
                    .filter(|&&byte| byte == b'\n')
                    .count();
                sleeps.push((lines, delay.as_millis() as u64));
            },
        )
        .unwrap();
        let expected = if input.is_empty() || input.ends_with('\n') {
            input.to_owned()
        } else {
            format!("{input}\n")
        };
        assert_eq!(*output.0.borrow(), expected.as_bytes());
        sleeps
    }

    #[test]
    fn bursts_keep_line_pacing_and_pause_only_between_groups() {
        let burst = burst_config(Some(3), Some(1.0)).unwrap();
        assert_eq!(
            recording("a\nb\nc\nd\ne\nf\ng", 0, burst),
            vec![
                (1, 250),
                (2, 250),
                (3, 250),
                (3, 1000),
                (4, 250),
                (5, 250),
                (6, 250),
                (6, 1000),
                (7, 250),
            ]
        );
        assert_eq!(
            recording("a\nb\nc\n", 0, burst),
            vec![(1, 250), (2, 250), (3, 250)]
        );
        assert_eq!(recording("café λ\n\n", 0, burst), vec![(1, 250), (2, 250)]);
        assert!(recording("", 0, burst).is_empty());
    }

    #[test]
    fn initial_lines_are_immediate_and_do_not_count_towards_bursts() {
        let burst = burst_config(Some(2), Some(1.0)).unwrap();
        assert_eq!(
            recording("a\nb\nc\nd\ne\nf\n", 3, burst),
            vec![(4, 250), (5, 250), (5, 1000), (6, 250),]
        );
        assert!(recording("a\nb\n", 3, burst).is_empty());
    }

    #[test]
    fn single_line_bursts_and_disabled_bursts() {
        assert_eq!(
            recording("a\nb\nc\n", 0, burst_config(Some(1), Some(1.0)).unwrap()),
            vec![(1, 250), (1, 1000), (2, 250), (2, 1000), (3, 250)]
        );
        assert_eq!(
            recording("a\nb\nc\n", 0, None),
            vec![(1, 250), (2, 250), (3, 250)]
        );
        assert_eq!(recording("a\nb\nc\n", 2, None), vec![(3, 250)]);
    }

    #[test]
    fn read_errors_do_not_trigger_a_burst_pause() {
        let mut sleeps = Vec::new();
        let result = stream_lines(
            &b"ok\n\xff\n"[..],
            Vec::new(),
            Duration::from_millis(250),
            0,
            burst_config(Some(1), Some(1.0)).unwrap(),
            |delay| sleeps.push(delay),
        );
        assert!(result.is_err());
        assert_eq!(sleeps, vec![Duration::from_millis(250)]);
    }

    #[test]
    fn positive_values_must_be_finite_and_greater_than_zero() {
        assert!(is_positive(1.0));
        assert!(is_positive(0.1));
        assert!(!is_positive(0.0));
        assert!(!is_positive(-1.0));
        assert!(!is_positive(f64::NAN));
        assert!(!is_positive(f64::INFINITY));
    }

    #[test]
    fn default_delay_is_ten_lines_per_second() {
        assert_eq!(default_delay(), Duration::from_millis(100));
    }

    #[test]
    fn compute_delay_uses_lines_per_second() {
        assert_eq!(
            compute_delay(2.0, "lines-per-second"),
            Duration::from_millis(500)
        );
    }
}
