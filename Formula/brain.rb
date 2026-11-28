# frozen_string_literal: true

# brain: a calm to-do list for your terminal. Install with:
#   brew tap juliaendrigo/brain https://github.com/juliaendrigo/brain
#   brew trust juliaendrigo/brain
#   brew install brain
class Brain < Formula
  desc "Calm to-do list for your terminal"
  homepage "https://github.com/juliaendrigo/brain"
  url "https://github.com/juliaendrigo/brain/archive/refs/tags/v1.3.1.tar.gz"
  sha256 "c3a6482ea62b6084e9c117681c34cc3849277d3932ff0b5f5e9f8ae0a1d99d64"
  license "MIT"

  bottle do
    root_url "https://github.com/juliaendrigo/brain/releases/download/v1.3.1"
    sha256 cellar: :any_skip_relocation, all: "f775b42843ee7d62c148d63597170d8a28ff5815fcf30349d254c1cc148dcd83"
  end


  depends_on "python@3.13"

  def install
    libexec.install "brain.py"
    # a launcher with no fixed paths, so one bottle works on every Mac (/opt/homebrew or /usr/local):
    # it follows its own link back to the Cellar, then finds Homebrew's python@3.13 next to it
    launcher = <<~SH
      #!/bin/bash
      self="$0"
      while [ -L "$self" ]; do
        link="$(readlink "$self")"
        case "$link" in /*) self="$link" ;; *) self="$(dirname "$self")/$link" ;; esac
      done
      here="$(cd "$(dirname "$self")/.." && pwd)"
      exec "$here/../../../opt/python@3.13/bin/python3.13" "$here/libexec/brain.py" "$@"
    SH
    %w[t brain].each { |name| (bin/name).write launcher }
  end

  test do
    assert_match "a calm to-do list", shell_output("#{bin}/t help")
  end
end
