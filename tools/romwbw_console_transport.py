"""Small reviewed CLI transport correction over the pinned upstream snapshot."""
import hashlib


def apply(directory):
    path=directory/'romwbw_emu/src/emu_io_cli.cc'
    original=path.read_text()
    old='''  // CP/M sends \\r\\n, but Unix terminals only need \\n
  // Skip \\r to avoid double-spacing issues
  if (ch != '\\r') {
    putchar(ch);
    fflush(stdout);
  }'''
    new='''  // Guest CR and LF are independent terminal controls. Raw output mode
  // below prevents the host line discipline from adding its own CR.
  putchar(ch);
  fflush(stdout);'''
    if original.count(old)!=1:raise ValueError('CLI output patch preimage changed')
    marker='    struct termios raw = original_termios;'
    if original.count(marker)!=1:raise ValueError('CLI termios patch preimage changed')
    changed=original.replace(old,new).replace(marker,marker+'''
    // BetterCP/M: preserve guest cursor controls. Debugger/canonical mode
    // restores original_termios, including normal host newline processing.
    raw.c_oflag &= ~OPOST;''')
    path.write_text(changed)
    return {'romwbw_emu/src/emu_io_cli.cc':hashlib.sha256(path.read_bytes()).hexdigest()}
