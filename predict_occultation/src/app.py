import shlex

from parsl import bash_app


@bash_app
def run_pipeline(args, stderr="std.err", stdout="std.out"):
    script = shlex.quote("%s/run.sh" % args[0])
    quoted = " ".join(shlex.quote(str(a)) for a in args[1:])
    return "/bin/bash --login %s %s" % (script, quoted)


@bash_app
def test(args, stderr="std.err", stdout="std.out"):
    return "echo `/bin/hostname` && sleep 300"
