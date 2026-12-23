# Registro de cambios

## [Sin publicar]
### 2026-12-23
- Fondo Wayland: corregida una fuga de memoria de unos 420 bytes por fotograma (cerca de 90 MB por hora a 60 FPS). El *framebuffer* de GTK se detecta solo cuando cambia de tamaño y no en cada fotograma.
- Fondo Wayland: si falla la creación del renderizador se vuelve a intentar a los 2 s (antes quedaba sin dibujar para siempre); al agotar los reintentos del contexto GL se cierra la ventana, que tapaba el fondo fijo, y se prueba otra vez cuando cambian los monitores; un segundo lanzamiento ya no duplica la captura de audio.
- Audio: los bloques en silencio no pasan por la FFT (resultado idéntico, menos CPU) y los fallos de `parec` se avisan en lugar de terminar la captura sin mensaje.
- Configuración: un valor de tipo incorrecto en `config.toml` o `shapes.json` se avisa y se sustituye en lugar de cerrar el programa o detener la recarga en vivo; si el archivo queda ilegible se conserva la última configuración válida. `[peaks]` y todo `[color]` se aplican también en la recarga en vivo.
- FPS en reposo: `idle_fps` ya no puede superar a `max_fps` en el modo ventana.
- Configurador web: comprueba la cabecera `Host` (evita el *DNS rebinding*), rechaza con error los datos mal formados o demasiado grandes (antes respondía «guardado» sin guardar), y un puerto ocupado ya no cierra el visualizador.
- Instaladores: exigen Python 3.11 (`tomllib`), localizan `gtk4-layer-shell` también en Debian, Ubuntu y Fedora, y en Windows se detienen si falla un paso.

### 2026-12-09
- Nueva opción `[color] idle_color` (`"#rrggbb"`, vacía por defecto): en reposo, sin audio, el anillo y las mallas 3D se mezclan hacia ese color atenuado (×0,55) en lugar del gris fijo. Pensada para que otro programa (por ejemplo, un tema que cambia con la hora) tiña el visualizador; se recarga en vivo como el resto de `config.toml`.
- Fondo Wayland: arreglado «Unable to create a GL context» (el fondo animado no aparecía). GTK 4 elegía OpenGL ES para su contexto (NVIDIA 620 + EGL) y no podía crear el OpenGL 3.3 de escritorio que pide el `GLArea`; ahora se fija `GDK_DISABLE=gles-api` antes de cargar GTK. Además, si el contexto falla (por ejemplo, la GPU aún no lista al iniciar sesión), la ventana se recrea con espera creciente (1 s a 10 s, hasta 30 intentos) en lugar de quedarse sin dibujar.

## [1.1.0] - 2026-11-24
- Optimización de CPU en mallas 3D plexus (caché de geometría estática, cálculo aislado para electrones del átomo, empaquetado vectorizado con NumPy y reutilización de proyección para el eco) y vectorización matricial de bandas FFT estéreo en `AudioEngine`.
- Optimización del shader 2D (`ncs_ring.frag`): eliminación de cálculo muerto (`atan`), reutilización del muestreo SDF para el eco, recorte temprano por radio máximo, rotación de constelación precalculada en CPU y modos ligeros para constelación y halos.
- Escalado interno opcional por *framebuffer* (`blit.frag`, `render_scale` de 0.35× a 1.0×) y limitación inteligente de FPS activos y en reposo tanto en ventana como en fondo Wayland.
- Sección **Calidad y rendimiento** en el configurador web (`--ui`) con 5 perfiles (*Máxima*, *Alta*, *Equilibrada*, *Ligera*, *Ultra ahorro*) y controles finos en vivo, más caché de mallas 3D en la vista previa JS.

## [1.0.0] - 2026-11-22
- Lanzamiento inicial multiplataforma (Linux, Windows y macOS).
- Motor estéreo en tiempo real (`parec` en Linux PipeWire/PulseAudio, loopback WASAPI con `soundcard` en Windows y soporte macOS + modo `--demo` integrado).
- 3 niveles independientes con formas básicas 2D (9 predefinidas), lienzo de dibujo simétrico acotado entre circunferencias guía (SDF 2D sin pellizcos) y 8 figuras 3D rotatorias estilo plexus (incluyendo **Esfera plexus** y **Átomo**).
- Líneas de eco por nivel configurables para permanecer invisibles y aparecer solo cerca del máximo de la onda.
- Configurador web local integrado (`resonexuz --ui`) con vista previa animada en vivo y recarga en caliente.
- Modo fondo animado en Wayland (`gtk4-layer-shell`) con soporte multimonitor EGL, y modo ventana/fondo en Windows y macOS.
- Empaquetado Docker (`Dockerfile` + `docker-compose.yml`) y workflows de GitHub Actions (`ci.yml` + `release.yml` para binarios portables en Linux, Windows `.exe` y macOS).
