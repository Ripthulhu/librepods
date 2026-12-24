#include "commands.hpp"
#include "instance.hpp"
#include <QBuffer>
#include <QCoreApplication>
#include <QEventLoop>
#include <QProcess>
#include <QTemporaryDir>

class FailedWrite : public QBuffer {
public:
    qint64 result = -1;
    qint64 writeData(const char *, qint64) override { return result; }
};

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    QTemporaryDir directory;
    if (argc != 2 || !directory.isValid()) qFatal("Missing command or test directory");
    const auto path = directory.filePath("app_server");
    auto run = [&](const QStringList &arguments, int expected, const QByteArray &error = {}) {
        QProcess process;
        auto environment = QProcessEnvironment::systemEnvironment();
        environment.insert("TMPDIR", directory.path());
        process.setProcessEnvironment(environment);
        QEventLoop loop;
        QObject::connect(&process, &QProcess::finished, &loop, &QEventLoop::quit);
        QTimer::singleShot(3000, &loop, &QEventLoop::quit);
        process.start(argv[1], arguments);
        loop.exec();
        const auto output = process.readAllStandardError();
        if (process.state() != QProcess::NotRunning || process.exitStatus() != QProcess::NormalExit ||
            process.exitCode() != expected || (error.isEmpty() ? !output.isEmpty() : !output.contains(error)))
            qFatal("Unexpected result for %s: %d %s", qPrintable(arguments.join(' ')), process.exitCode(), output.constData());
    };

    run({}, 2, "Usage");
    run({"noise:acn"}, 2, "Usage");
    run({"noise:anc", "extra"}, 2, "Usage");
    run({"reopen"}, 2, "Usage");
    run({"noise:off"}, 1, "Could not connect");

    QLocalServer server;
    if (!server.listen(path)) qFatal("Cannot start test server");
    QIODevice *current = nullptr;
    bool reopened = false;
    LocalCommands::serve(server, &app, [&] { reopened = true; }, [&] { return current; });
    run({"noise:transparency"}, 1, "No AirPods");
    FailedWrite failed;
    failed.open(QIODevice::WriteOnly);
    current = &failed;
    run({"noise:anc"}, 1, "Could not queue");
    failed.result = 3;
    run({"noise:anc"}, 1, "Could not queue");

    QBuffer device;
    device.open(QIODevice::WriteOnly);
    current = &device;
    QLocalServer second;
    if (!startOrReopen(second, path) || second.isListening()) qFatal("Second instance failed");
    for (const auto &command : {"noise:off", "noise:anc", "noise:transparency", "noise:adaptive"})
        run({command}, 0);
    QByteArray expected;
    for (int mode = 1; mode <= 4; ++mode) expected += ControlCommand::createCommand(0x0d, mode);
    if (!reopened || device.data() != expected) qFatal("Lost reopen or incorrect AirPods packets");

    auto send = [&](const QByteArray &line) {
        QLocalSocket client;
        QEventLoop loop;
        QObject::connect(&client, &QLocalSocket::disconnected, &loop, &QEventLoop::quit);
        QTimer::singleShot(2000, &loop, &QEventLoop::quit);
        client.connectToServer(path);
        if (!client.waitForConnected(500)) qFatal("Raw client failed to connect");
        client.write("noise:");
        QTimer::singleShot(20, &client, [&] { client.write(line); });
        loop.exec();
        return client.readAll();
    };
    if (send("typo\n") != "Invalid command\n" || send("off\nnoise:anc\n") != "Invalid command\n" ||
        device.data() != expected)
        qFatal("Invalid wire command succeeded");
    if (send("anc\n") != "ok\n" || device.data() != expected + ControlCommand::createCommand(0x0d, 2))
        qFatal("Fragmented command failed");

    server.close();
    QLocalServer silent;
    if (!silent.listen(path)) qFatal("Cannot start silent server");
    run({"noise:anc"}, 1, "No reply");
    silent.close();
    QLocalServer malformed;
    if (!malformed.listen(path)) qFatal("Cannot start malformed server");
    QObject::connect(&malformed, &QLocalServer::newConnection, [&] {
        auto *client = malformed.nextPendingConnection();
        QObject::connect(client, &QLocalSocket::readyRead, [client] {
            client->readAll();
            client->write("ok?\n");
            client->disconnectFromServer();
        });
    });
    run({"noise:anc"}, 1, "Unexpected reply");
    return 0;
}
