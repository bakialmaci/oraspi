/* _pizero: the Python side of pizero.c. The classes are in pizero.py. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <errno.h>

#include "pizero.h"

static PyObject *os_error(void)
{
    return PyErr_SetFromErrno(PyExc_OSError);
}

/* A GPIO number from a Python int. -1 with an exception when it is not one. */
static long pin_arg(PyObject *obj)
{
    long pin = PyLong_AsLong(obj);

    if (pin < 0 || pin > 53) {
        if (!PyErr_Occurred())
            PyErr_SetString(PyExc_ValueError, "GPIO number must be 0 to 53");
        return -1;
    }
    return pin;
}

/* ---- GPIO: the calls made most often take their arguments directly ---- */

static PyObject *gpio_write(PyObject *self, PyObject *const *args, Py_ssize_t n)
{
    long pin;
    int value;

    if (n != 2) {
        PyErr_SetString(PyExc_TypeError, "gpio_write(pin, value)");
        return NULL;
    }
    pin = pin_arg(args[0]);
    value = PyObject_IsTrue(args[1]);
    if (pin < 0 || value < 0)
        return NULL;
    pz_gpio_write(pin, value);
    Py_RETURN_NONE;
}

static PyObject *gpio_read(PyObject *self, PyObject *arg)
{
    long pin = pin_arg(arg);

    if (pin < 0)
        return NULL;
    return PyLong_FromLong(pz_gpio_read(pin));
}

static PyObject *gpio_set(PyObject *self, PyObject *arg)
{
    unsigned long mask = PyLong_AsUnsignedLongMask(arg);

    if (PyErr_Occurred())
        return NULL;
    pz_gpio_set(mask);
    Py_RETURN_NONE;
}

static PyObject *gpio_clear(PyObject *self, PyObject *arg)
{
    unsigned long mask = PyLong_AsUnsignedLongMask(arg);

    if (PyErr_Occurred())
        return NULL;
    pz_gpio_clear(mask);
    Py_RETURN_NONE;
}

static PyObject *gpio_levels(PyObject *self, PyObject *unused)
{
    return PyLong_FromUnsignedLong(pz_gpio_levels());
}

static PyObject *gpio_mode(PyObject *self, PyObject *args)
{
    PyObject *pin_obj;
    long pin;
    int mode;

    if (!PyArg_ParseTuple(args, "Oi", &pin_obj, &mode))
        return NULL;
    pin = pin_arg(pin_obj);
    if (pin < 0)
        return NULL;
    pz_gpio_mode(pin, mode);
    Py_RETURN_NONE;
}

static PyObject *gpio_get_mode(PyObject *self, PyObject *arg)
{
    long pin = pin_arg(arg);

    if (pin < 0)
        return NULL;
    return PyLong_FromLong(pz_gpio_get_mode(pin));
}

static PyObject *gpio_pull(PyObject *self, PyObject *args)
{
    PyObject *pin_obj;
    long pin;
    int pull;

    if (!PyArg_ParseTuple(args, "Oi", &pin_obj, &pull))
        return NULL;
    pin = pin_arg(pin_obj);
    if (pin < 0)
        return NULL;
    pz_gpio_pull(pin, pull);
    Py_RETURN_NONE;
}

static PyObject *gpio_pulse(PyObject *self, PyObject *args)
{
    PyObject *pin_obj;
    long pin;
    unsigned us;

    if (!PyArg_ParseTuple(args, "OI", &pin_obj, &us))
        return NULL;
    pin = pin_arg(pin_obj);
    if (pin < 0)
        return NULL;
    pz_gpio_pulse(pin, us);
    Py_RETURN_NONE;
}

static PyObject *gpio_pulse_in(PyObject *self, PyObject *args)
{
    PyObject *pin_obj;
    long pin, us;
    int level;
    unsigned timeout_us;

    if (!PyArg_ParseTuple(args, "OpI", &pin_obj, &level, &timeout_us))
        return NULL;
    pin = pin_arg(pin_obj);
    if (pin < 0)
        return NULL;
    Py_BEGIN_ALLOW_THREADS
    us = pz_gpio_pulse_in(pin, level, timeout_us);
    Py_END_ALLOW_THREADS
    if (us < 0)
        Py_RETURN_NONE;
    return PyLong_FromLong(us);
}

static PyObject *gpio_watch(PyObject *self, PyObject *args)
{
    PyObject *pin_obj;
    long pin;
    int edges, pull, fd;
    unsigned debounce_us;

    if (!PyArg_ParseTuple(args, "OiiI", &pin_obj, &edges, &pull, &debounce_us))
        return NULL;
    pin = pin_arg(pin_obj);
    if (pin < 0)
        return NULL;
    fd = pz_gpio_watch(pin, edges, pull, debounce_us);
    if (fd < 0)
        return os_error();
    return PyLong_FromLong(fd);
}

static PyObject *gpio_event(PyObject *self, PyObject *args)
{
    int fd, timeout_ms, edge;
    uint64_t time_ns;

    if (!PyArg_ParseTuple(args, "ii", &fd, &timeout_ms))
        return NULL;
    for (;;) {
        Py_BEGIN_ALLOW_THREADS
        edge = pz_gpio_event(fd, timeout_ms, &time_ns);
        Py_END_ALLOW_THREADS
        if (edge >= 0 || errno != EINTR)
            break;
        /* A signal: let Python handle it (Ctrl-C), then wait again. */
        if (PyErr_CheckSignals() < 0)
            return NULL;
    }
    if (edge < 0)
        return os_error();
    if (edge == 0)
        Py_RETURN_NONE;
    return Py_BuildValue("iK", edge, (unsigned long long)time_ns);
}

/* ---- Time ---- */

static PyObject *micros(PyObject *self, PyObject *unused)
{
    return PyLong_FromUnsignedLongLong(pz_micros());
}

static PyObject *delay_us(PyObject *self, PyObject *arg)
{
    unsigned long us = PyLong_AsUnsignedLong(arg);

    if (PyErr_Occurred())
        return NULL;
    if (us > 1000) {
        Py_BEGIN_ALLOW_THREADS
        pz_delay_us(us);
        Py_END_ALLOW_THREADS
    } else {
        pz_delay_us(us);
    }
    Py_RETURN_NONE;
}

/* ---- PWM ---- */

static PyObject *pwm_start(PyObject *self, PyObject *args)
{
    unsigned pin;
    double hz, duty;

    if (!PyArg_ParseTuple(args, "Idd", &pin, &hz, &duty))
        return NULL;
    if (pz_pwm_start(pin, hz, duty) < 0)
        return os_error();
    Py_RETURN_NONE;
}

static PyObject *pwm_duty(PyObject *self, PyObject *args)
{
    unsigned pin;
    double duty;

    if (!PyArg_ParseTuple(args, "Id", &pin, &duty))
        return NULL;
    if (pz_pwm_duty(pin, duty) < 0)
        return os_error();
    Py_RETURN_NONE;
}

static PyObject *pwm_stop(PyObject *self, PyObject *args)
{
    unsigned pin;

    if (!PyArg_ParseTuple(args, "I", &pin))
        return NULL;
    if (pz_pwm_stop(pin) < 0)
        return os_error();
    Py_RETURN_NONE;
}

/* ---- I2C ---- */

static PyObject *i2c_open(PyObject *self, PyObject *args)
{
    int bus, fd;

    if (!PyArg_ParseTuple(args, "i", &bus))
        return NULL;
    fd = pz_i2c_open(bus);
    if (fd < 0)
        return os_error();
    return PyLong_FromLong(fd);
}

/* i2c_transfer(fd, addr, tx or None, nrx): bytes when nrx is not 0. */
static PyObject *i2c_transfer(PyObject *self, PyObject *args)
{
    Py_buffer tx = { 0 };
    Py_ssize_t nrx = 0;
    PyObject *rx = NULL;
    int fd, addr, err;

    if (!PyArg_ParseTuple(args, "iiz*|n", &fd, &addr, &tx, &nrx))
        return NULL;
    if (nrx > 0) {
        rx = PyBytes_FromStringAndSize(NULL, nrx);
        if (!rx) {
            PyBuffer_Release(&tx);
            return NULL;
        }
    }
    Py_BEGIN_ALLOW_THREADS
    err = pz_i2c_transfer(fd, addr, tx.buf, tx.len, rx ? PyBytes_AS_STRING(rx) : NULL, rx ? nrx : 0);
    Py_END_ALLOW_THREADS
    PyBuffer_Release(&tx);
    if (err < 0) {
        Py_XDECREF(rx);
        return os_error();
    }
    if (rx)
        return rx;
    Py_RETURN_NONE;
}

static PyObject *i2c_probe(PyObject *self, PyObject *args)
{
    int fd, addr;

    if (!PyArg_ParseTuple(args, "ii", &fd, &addr))
        return NULL;
    return PyBool_FromLong(pz_i2c_probe(fd, addr));
}

/* ---- SPI ---- */

static PyObject *spi_open(PyObject *self, PyObject *args)
{
    int bus, cs, mode, fd;
    unsigned hz;

    if (!PyArg_ParseTuple(args, "iiIi", &bus, &cs, &hz, &mode))
        return NULL;
    fd = pz_spi_open(bus, cs, hz, mode);
    if (fd < 0)
        return os_error();
    return PyLong_FromLong(fd);
}

/*
 * spi_transfer(fd, tx or None, nrx): with tx, sends it and returns what came
 * in at the same time (or None when nrx is 0). Without tx, reads nrx bytes.
 */
static PyObject *spi_transfer(PyObject *self, PyObject *args)
{
    Py_buffer tx = { 0 };
    Py_ssize_t nrx = 0, n;
    PyObject *rx = NULL;
    int fd, err;

    if (!PyArg_ParseTuple(args, "iz*|n", &fd, &tx, &nrx))
        return NULL;
    n = tx.buf ? tx.len : nrx;
    if (nrx > 0) {
        rx = PyBytes_FromStringAndSize(NULL, n);
        if (!rx) {
            PyBuffer_Release(&tx);
            return NULL;
        }
    }
    Py_BEGIN_ALLOW_THREADS
    err = pz_spi_transfer(fd, tx.buf, rx ? PyBytes_AS_STRING(rx) : NULL, n);
    Py_END_ALLOW_THREADS
    PyBuffer_Release(&tx);
    if (err < 0) {
        Py_XDECREF(rx);
        return os_error();
    }
    if (rx)
        return rx;
    Py_RETURN_NONE;
}

/* ---- Serial port and board ---- */

static PyObject *uart_open(PyObject *self, PyObject *args)
{
    const char *dev;
    unsigned baud;
    int fd;

    if (!PyArg_ParseTuple(args, "sI", &dev, &baud))
        return NULL;
    fd = pz_uart_open(dev, baud);
    if (fd < 0)
        return PyErr_SetFromErrnoWithFilename(PyExc_OSError, dev);
    return PyLong_FromLong(fd);
}

static PyObject *temperature(PyObject *self, PyObject *unused)
{
    return PyFloat_FromDouble(pz_temperature());
}

static PyObject *throttled(PyObject *self, PyObject *unused)
{
    int bits = pz_throttled();

    if (bits < 0)
        return os_error();
    return PyLong_FromLong(bits);
}

static PyObject *led(PyObject *self, PyObject *arg)
{
    int on = arg == Py_None ? -1 : PyObject_IsTrue(arg);

    if (pz_led(on) < 0)
        return os_error();
    Py_RETURN_NONE;
}

static PyObject *w1_temperature(PyObject *self, PyObject *args)
{
    const char *id = NULL;
    double celsius;

    if (!PyArg_ParseTuple(args, "|z", &id))
        return NULL;
    if (pz_w1_temperature(id, &celsius) < 0)
        return os_error();
    return PyFloat_FromDouble(celsius);
}

static PyMethodDef methods[] = {
    { "gpio_write", (PyCFunction)(void (*)(void))gpio_write, METH_FASTCALL, "gpio_write(pin, value)" },
    { "gpio_read", gpio_read, METH_O, "gpio_read(pin) -> 0 or 1" },
    { "gpio_set", gpio_set, METH_O, "gpio_set(mask): GPIO 0 to 31 high where the mask has a 1" },
    { "gpio_clear", gpio_clear, METH_O, "gpio_clear(mask): GPIO 0 to 31 low where the mask has a 1" },
    { "gpio_levels", gpio_levels, METH_NOARGS, "gpio_levels() -> the levels of GPIO 0 to 31" },
    { "gpio_mode", gpio_mode, METH_VARARGS, "gpio_mode(pin, mode)" },
    { "gpio_get_mode", gpio_get_mode, METH_O, "gpio_get_mode(pin) -> mode" },
    { "gpio_pull", gpio_pull, METH_VARARGS, "gpio_pull(pin, pull)" },
    { "gpio_pulse", gpio_pulse, METH_VARARGS, "gpio_pulse(pin, us): high for us microseconds" },
    { "gpio_pulse_in", gpio_pulse_in, METH_VARARGS, "gpio_pulse_in(pin, level, timeout_us) -> us or None" },
    { "gpio_watch", gpio_watch, METH_VARARGS, "gpio_watch(pin, edges, pull, debounce_us) -> fd" },
    { "gpio_event", gpio_event, METH_VARARGS, "gpio_event(fd, timeout_ms) -> (edge, time_ns) or None" },
    { "micros", micros, METH_NOARGS, "micros() -> microseconds since the board started" },
    { "delay_us", delay_us, METH_O, "delay_us(us): exact wait" },
    { "pwm_start", pwm_start, METH_VARARGS, "pwm_start(pin, hz, duty)" },
    { "pwm_duty", pwm_duty, METH_VARARGS, "pwm_duty(pin, duty)" },
    { "pwm_stop", pwm_stop, METH_VARARGS, "pwm_stop(pin)" },
    { "i2c_open", i2c_open, METH_VARARGS, "i2c_open(bus) -> fd" },
    { "i2c_transfer", i2c_transfer, METH_VARARGS, "i2c_transfer(fd, addr, tx, nrx) -> bytes or None" },
    { "i2c_probe", i2c_probe, METH_VARARGS, "i2c_probe(fd, addr) -> bool" },
    { "spi_open", spi_open, METH_VARARGS, "spi_open(bus, cs, hz, mode) -> fd" },
    { "spi_transfer", spi_transfer, METH_VARARGS, "spi_transfer(fd, tx, nrx) -> bytes or None" },
    { "uart_open", uart_open, METH_VARARGS, "uart_open(dev, baud) -> fd" },
    { "temperature", temperature, METH_NOARGS, "temperature() -> degrees Celsius of the chip" },
    { "throttled", throttled, METH_NOARGS, "throttled() -> power state bits" },
    { "led", led, METH_O, "led(on): the green LED. None gives it back to SD card activity" },
    { "w1_temperature", w1_temperature, METH_VARARGS, "w1_temperature(id=None) -> degrees Celsius" },
    { NULL, NULL, 0, NULL },
};

static struct PyModuleDef module = { PyModuleDef_HEAD_INIT, "_pizero", NULL, -1, methods, NULL, NULL, NULL, NULL };

PyMODINIT_FUNC PyInit__pizero(void)
{
    static const struct { const char *name; int value; } constants[] = {
        { "IN", PZ_IN }, { "OUT", PZ_OUT }, { "ALT0", PZ_ALT0 }, { "ALT1", PZ_ALT1 }, { "ALT2", PZ_ALT2 },
        { "ALT3", PZ_ALT3 }, { "ALT4", PZ_ALT4 }, { "ALT5", PZ_ALT5 },
        { "PULL_OFF", PZ_PULL_OFF }, { "PULL_DOWN", PZ_PULL_DOWN }, { "PULL_UP", PZ_PULL_UP },
        { "RISING", PZ_RISING }, { "FALLING", PZ_FALLING }, { "BOTH", PZ_BOTH },
    };
    PyObject *m;
    size_t i;

    if (pz_init() < 0) {
        PyErr_SetString(PyExc_OSError, "pizero: cannot open /dev/mem (run as root)");
        return NULL;
    }
    m = PyModule_Create(&module);
    if (!m)
        return NULL;
    for (i = 0; i < sizeof constants / sizeof constants[0]; i++)
        PyModule_AddIntConstant(m, constants[i].name, constants[i].value);
    return m;
}
