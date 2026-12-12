| BWRAP(1) | User Commands | BWRAP(1) | 

# NAME

bwrap - container setup utility

# SYNOPSIS

**bwrap** [*OPTION*...] [*COMMAND*]

# DESCRIPTION

**bwrap** is an unprivileged low-level sandboxing tool. You are
    unlikely to use it directly from the commandline, although that is
  possible.

It works by creating a new, completely empty, filesystem namespace where the root is on a tmpfs that is invisible from the host, and which will be automatically cleaned up when the last process exits. You can then use commandline options to construct the root filesystem and process environment for the command to run in the namespace.

By default, **bwrap** creates a new mount namespace for the
    sandbox. Optionally it also sets up new user, ipc, pid, network and uts
    namespaces (but note the user namespace is required if bwrap is not run as
    root). The application in the sandbox can be made to run with a different
    UID and GID.

If needed (e.g. when using a PID namespace) **bwrap** is
    running a minimal pid 1 process in the sandbox that is responsible for
    reaping zombies. It also detects when the initial application process (pid
    2) dies and reports its exit status back to the original spawner. The pid 1
    process exits to clean up the sandbox when there are no other processes in
    the sandbox left.

# OPTIONS

When options are used multiple times, the last option wins, unless otherwise specified.

An empty string is not a valid path, so options that take a path reject it with an error.

General options:

**--help**

**--version**

**--args ****FD**

**--argv0 ****VALUE**

**--level-prefix**

Options related to kernel namespaces:

**--unshare-user**

**--unshare-user-try**

**--unshare-ipc**

**--unshare-pid**

**--unshare-net**

**--unshare-uts**

**--unshare-cgroup**

**--unshare-cgroup-try**

**--unshare-all**

**--unshare-user-try**

**--unshare-ipc**

**--unshare-pid**

**--unshare-net**

**--unshare-uts**

**--unshare-cgroup-try**

**--share-net**

**--unshare-all**or

**--unshare-net**

**--userns ****FD**

**--userns2 ****FD**

This is useful because sometimes bubblewrap itself creates nested user namespaces (to work around some kernel issues) and --userns2 can be used to enter these.

**--disable-userns**

**--unshare-user**.

**--assert-userns-disabled**

**--userns**to check that the given user namespace has already been set up to prevent the creation of further user namespaces.

**--pidns ****FD**

Note that this can be combined with --unshare-pid, and in that case it means that the sandbox will be in its own pid namespace, which is a child of the passed in one.

**--uid ****UID**

**--unshare-user**)

**--gid ****GID**

**--unshare-user**)

**--hostname ****HOSTNAME**

**--unshare-uts**)

Options about environment setup:

**--chdir ****DIR**

**--setenv ****VAR**** ****VALUE**

**--unsetenv ****VAR**

**--clearenv**

**PWD**and any that are subsequently set by

**--setenv**

Options for monitoring the sandbox from the outside:

**--lock-file ****DEST**

**--sync-fd ****FD**

Filesystem related options. These are all operations that modify the filesystem directly, or mounts stuff in the filesystem. These are applied in the order they are given as arguments.

Any missing parent directories that are required to create a
    specified destination are automatically created as needed. Their permissions
    are normally set to 0755 (rwxr-xr-x). However, if a **--perms** option is
    in effect, and it sets the permissions for group or other to zero, then
    newly-created parent directories will also have their corresponding
    permission set to zero. **--size** modifies the size of the created mount
    when preceding a **--tmpfs** action; **--perms** and **--size** can
    be combined.

**--perms ****OCTAL**

**--perms**and

**--size**can be combined: --perms 0700 --size 10485760 --tmpfs /s will apply permissions as well as a maximum size to the created tmpfs.

**--size ****BYTES**

**--perms**and

**--size**can be combined: --size 10485760 --perms 0700 --tmpfs /s will apply permissions as well as a maximum size to the created tmpfs.

**--bind ****SRC**** ****DEST**

**--bind-try ****SRC**** ****DEST**

**--bind**but ignores non-existent SRC

**--dev-bind ****SRC**** ****DEST**

**--dev-bind-try ****SRC**** ****DEST**

**--dev-bind**but ignores non-existent SRC

**--ro-bind ****SRC**** ****DEST**

**--ro-bind-try ****SRC**** ****DEST**

**--ro-bind**but ignores non-existent SRC

**--remount-ro ****DEST**

**--overlay-src ****SRC**

This option can be used multiple times to provide multiple sources. The sources are overlaid in the order given, with the first source on the command line at the bottom of the stack: if a given path to be read exists in more than one source, the file is read from the last such source specified.

(For readers familiar with overlayfs, note that this is the reverse of the order used by the kernel's lowerdir mount option.)

**--overlay ****RWSRC**** ****WORKDIR****
    ****DEST**

**--tmp-overlay ****DEST**

**--ro-overlay ****DEST**

**--overlay-src**on DEST. DEST will contain the union of all the files in all the layers.

With --overlay all writes will go to RWSRC. Reads will come
    preferentially from RWSRC, and then from any **--overlay-src** paths.
    WORKDIR must be an empty directory on the same filesystem as RWSRC, and is
    used internally by the kernel.

With --tmp-overlay all writes will go to the tmpfs that hosts the sandbox root, in a location not accessible from either the host or the child process. Writes will therefore not be persisted across multiple runs.

With --ro-overlay the filesystem will be mounted read-only. This
    option requires at least two **--overlay-src** to precede it.

Using --ro-overlay or providing more than one **--overlay-src**
    requires a Linux kernel version of 4.0 or later.

Due to limitations of overlayfs, no host directory given via --overlay-src or --overlay may be an ancestor of another, after resolving symlinks. Depending on version, the Linux kernel may or may not enforce this, but if not then overlayfs's behavior is undefined.

For more information see the Overlay Filesystem documentation in the Linux kernel at https://www.kernel.org/doc/Documentation/filesystems/overlayfs.txt

**--proc ****DEST**

**--dev ****DEST**

**--tmpfs ****DEST**

**--perms**, it sets the mode of the tmpfs. Otherwise, the tmpfs has mode 0755. If the previous option was

**--size**, it sets the size in bytes of the tmpfs. Otherwise, the tmpfs has the default size.

**--mqueue ****DEST**

**--dir ****DEST**

**--perms**(use

**--chmod**if the permissions of an existing directory need to be changed). If the directory is newly created and the previous option was

**--perms**, it sets the mode of the directory. Otherwise, newly-created directories have mode 0755.

**--file ****FD**** ****DEST**

**--perms**, it sets the mode of the new file. Otherwise, the file has mode 0666 (note that this is not the same as

**--bind-data**).

**--bind-data ****FD**** ****DEST**

**--perms**, it sets the mode of the new file. Otherwise, the file has mode 0600 (note that this is not the same as

**--file**).

**--ro-bind-data ****FD**** ****DEST**

**--perms**, it sets the mode of the new file. Otherwise, the file has mode 0600 (note that this is not the same as

**--file**).

**--symlink ****SRC**** ****DEST**

Since version 0.9.0, it is not considered to be an error if DEST already exists as a symbolic link and its target is exactly SRC.

Before version 0.9.0, if DEST already existed, this would be treated as an error (even if its target was identical to SRC).

**--chmod ****OCTAL**** ****PATH**

Lockdown options:

**--seccomp ****FD**

**--add-seccomp-fd**if multiple seccomp programs are needed.

**--add-seccomp-fd ****FD**

**--seccomp**.

**--exec-label ****LABEL**

**--file-label ****LABEL**

**--block-fd ****FD**

**--userns-block-fd ****FD**

**--info-fd ****FD**

**--json-status-fd ****FD**

**"JSON lines" format**[1]). Each line is a single JSON object. After

**bwrap**has started the child process inside the sandbox, it writes an object with a child-pid member to the

**--json-status-fd**(this duplicates the older

**--info-fd**). The corresponding value is the process ID of the child process in the pid namespace from which

**bwrap**was run. If available, the namespace IDs are also included in the object with the child-pid; again, this duplicates the older

**--info-fd**. When the child process inside the sandbox exits,

**bwrap**writes an object with an exit-code member, and then closes the

**--json-status-fd**. The value corresponding to exit-code is the exit status of the child, in the usual shell encoding (n if it exited normally with status n, or 128+n if it was killed by signal n). Other members may be added to those objects in future versions of

**bwrap**, and other JSON objects may be added before or after the current objects, so readers must ignore members and objects that they do not understand.

**--new-session**

Note: In a general sandbox, if you don't use --new-session, it is recommended to use seccomp to disallow the TIOCSTI ioctl, otherwise the application can feed keyboard input to the terminal which can e.g. lead to out-of-sandbox command execution (see CVE-2017-5226).

**--die-with-parent**

**--as-pid-1**

**--cap-add ****CAP**

**--cap-drop ****CAP**

**--cap-add**and

**--cap-drop**options are processed in the order they are specified on the command line. Please be careful to the order they are specified.

**--not-a-security-boundary**

**bwrap**is not intended to create a security boundary between the sandbox and the host system. When this option is given, certain non-fatal sandbox setup failures (such as a subdirectory remount failing because an automounter did not respond in time) will produce a warning and will be skipped, rather than causing

**bwrap**to exit with an error. In future releases of bubblewrap the effect of this option might be extended to make other sandbox setup operations non-fatal

This option is intended for callers such as xdg-dbus-proxy or
    Steam that use **bwrap** to adjust the filesystem layout for a process,
    but do not rely on it to create a security boundary.

Other operations that are fundamental to establishing the sandbox
    (creating namespaces, **pivot_root**, dropping capabilities) will still
    cause a hard failure regardless of this option.

# ENVIRONMENT

**HOME**

**--chdir**has not been explicitly specified and the current cwd is not present inside the sandbox. The

**--setenv**option can be used to override the value that is used here.

# EXIT STATUS

The **bwrap** command returns the exit status of the initial
    application process (pid 2 in the sandbox).

# NOTES

- 1.
- "JSON lines" format

| Containers |