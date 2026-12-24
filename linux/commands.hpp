#pragma once

#include "airpods_packets.h"
#include <QLocalServer>
#include <QLocalSocket>
#include <QTimer>
#include <functional>

namespace LocalCommands {
inline constexpr char accepted[] = "ok\n";
inline constexpr char invalid[] = "Invalid command\n";
inline constexpr char disconnected[] = "No AirPods connected\n";
inline constexpr char writeFailed[] = "Could not queue the AirPods command\n";
inline constexpr int maxLineSize = 64;

inline QByteArray noisePacket(const QByteArray &command)
{
    using namespace AirPodsPackets::NoiseControl;
    if (command == "noise:off") return OFF;
    if (command == "noise:anc") return NOISE_CANCELLATION;
    if (command == "noise:transparency") return TRANSPARENCY;
    if (command == "noise:adaptive") return ADAPTIVE;
    return {};
}

inline bool queuePacket(QIODevice *device, const QByteArray &packet)
{
    return device && !packet.isEmpty() && device->write(packet) == packet.size();
}

// Each CLI connection carries one line. The single-instance launcher sends "reopen".
inline void serve(QLocalServer &server, QObject *owner, std::function<void()> reopen,
                  std::function<QIODevice *()> currentAirPods)
{
    QObject::connect(&server, &QLocalServer::newConnection, owner, [&server, owner, reopen, currentAirPods] {
        while (auto *client = server.nextPendingConnection()) {
            QObject::connect(client, &QLocalSocket::disconnected, client, &QObject::deleteLater);
            client->setReadBufferSize(maxLineSize);
            QTimer::singleShot(1500, client, &QLocalSocket::abort);
            QObject::connect(client, &QLocalSocket::readyRead, owner, [client, reopen, currentAirPods] {
                if (client->state() != QLocalSocket::ConnectedState) return;
                if (client->peek(maxLineSize) == "reopen") {
                    client->readAll();
                    reopen();
                } else {
                    if (!client->canReadLine() && client->bytesAvailable() < maxLineSize) return;
                    const auto request = client->readAll();
                    const auto packet = request.endsWith('\n') ? noisePacket(request.chopped(1)) : QByteArray();
                    if (packet.isEmpty()) client->write(invalid);
                    else if (auto *device = currentAirPods()) {
                        // The displayed mode may be a startup default or a stale report.
                        client->write(queuePacket(device, packet) ? accepted : writeFailed);
                    } else client->write(disconnected);
                }
                client->disconnectFromServer();
            });
        }
    });
}
}
