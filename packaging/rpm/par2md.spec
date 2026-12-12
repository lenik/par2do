# Version is injected by packaging/rpm/Makefile via `zfr version`.
# RPM Version cannot contain '-'; use `zfr version -r` (hyphens → '_').
# srcversion is the unsanitized Meson/git version and names the tarball.
%{!?version:%global version 0.0.0}
%{!?srcversion:%global srcversion %{version}}
%global debug_package %{nil}

Name:           par2md
Version:        %{version}
Release:        1%{?dist}
Summary:        convert simple parlang outlines to Markdown

License:        AGPL-3.0-or-later
URL:            https://github.com/lenik/par2md
Packager:       Lenik <par2md@bodz.net>
Source0:        %{name}-%{srcversion}.tar.xz
BuildArch:      noarch

BuildRequires:  meson
BuildRequires:  ninja-build
BuildRequires:  python3
BuildRequires:  gettext
BuildRequires:  asciidoctor

Requires:       python3

%description
par2md converts simple parlang (packup) outline text into Markdown
documents with section headings and checkbox todo items. It supports
indented and nested outline styles, with optional heading level offset.

%prep
%setup -q -n %{name}-%{srcversion}

%build
meson setup build \
    --prefix=%{_prefix} \
    --bindir=%{_bindir} \
    --datadir=%{_datadir} \
    --mandir=%{_mandir} \
    --sysconfdir=%{_sysconfdir} \
    --localstatedir=%{_localstatedir} \
    --buildtype=plain
meson compile -C build

%install
meson install -C build --destdir=%{buildroot}

%files
%{_bindir}/par2md
%{_bindir}/commons.py
%{_bindir}/parlang.py
%{_datadir}/bash-completion/completions/par2md
%{_mandir}/man1/par2md.1*
%{_datadir}/doc/%{name}/
%{_datadir}/locale/*/LC_MESSAGES/par2md.mo

%changelog
* Thu Aug 20 2026 Lenik <par2md@bodz.net>
- Align spec with debian/control (Meson, AGPL-3.0-or-later).
- Version comes from `zfr version`, the same method meson.build uses.
