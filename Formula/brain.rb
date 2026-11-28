# frozen_string_literal: true

# brain: a calm to-do list for your terminal. Install with:
#   brew tap juliaendrigo/brain https://github.com/juliaendrigo/brain
#   brew trust juliaendrigo/brain
#   brew install brain
class Brain < Formula
  desc "Calm to-do list for your terminal"
  homepage "https://github.com/juliaendrigo/brain"
  url "https://github.com/juliaendrigo/brain/archive/refs/tags/v1.2.0.tar.gz"
  sha256 "3db35ee57de344edacc1695a5197029b324195c3a9fa94f6c590db7ee669db6e"
  license "MIT"

  bottle do
    root_url "https://github.com/juliaendrigo/brain/releases/download/v1.2.0"
    sha256 cellar: :any_skip_relocation, all: "f7d6b206dfc86d59613ed3b15d03f68f585f7635e722d80059f33edcf4dc7119"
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
