#include "commands.hpp"
#include <QCoreApplication>
#include <QDeadlineTimer>
#include <QDir>
#include <QTextStream>

int main(int argc, char *argv[]) {
    QCoreApplication app(argc, argv);

    if (argc != 2 || LocalCommands::noisePacket(argv[1]).isEmpty()) {
        QTextStream(stderr) << "Usage: librepods-ctl <command>\n"
                            << "Commands:\n"
                            << "  noise:off           Disable noise control\n"
                            << "  noise:anc           Enable Active Noise Cancellation\n"
                            << "  noise:transparency  Enable Transparency mode\n"
                            << "  noise:adaptive      Enable Adaptive mode\n";
        return 2;
    }

    QLocalSocket socket;
    socket.setReadBufferSize(LocalCommands::maxLineSize);
    socket.connectToServer(QDir::temp().filePath("app_server"));

    if (!socket.waitForConnected(500)) {
        QTextStream(stderr) << "Could not connect to librepods (is it running?)\n";
        return 1;
    }

    const auto request = QByteArray(argv[1]) + '\n';
    if (socket.write(request) != request.size() ||
        (socket.bytesToWrite() && !socket.waitForBytesWritten(500)) || socket.bytesToWrite()) {
        QTextStream(stderr) << "Could not send the command to LibrePods\n";
        return 1;
    }

    QDeadlineTimer deadline(1000);
    while (!socket.canReadLine()) {
        if (deadline.hasExpired() || !socket.waitForReadyRead(deadline.remainingTime())) {
            QTextStream(stderr) << "No reply from LibrePods\n";
            return 1;
        }
    }
    const auto reply = socket.readAll();
    if (reply == LocalCommands::accepted) return 0;
    if (reply == LocalCommands::disconnected || reply == LocalCommands::writeFailed || reply == LocalCommands::invalid)
        QTextStream(stderr) << reply;
    else
        QTextStream(stderr) << "Unexpected reply from LibrePods\n";
    return 1;
}
