#ifndef MEDIACONTROLLER_H
#define MEDIACONTROLLER_H

#include <QHash>
#include <QObject>
#include <QTimer>
#include "pulseaudiocontroller.h"

class EarDetection;

class MediaController : public QObject
{
  Q_OBJECT
public:
  enum EarDetectionBehavior
  {
    PauseWhenOneRemoved,
    PauseWhenBothRemoved,
    Disabled
  };
  Q_ENUM(EarDetectionBehavior)

  explicit MediaController(QObject *parent = nullptr);
  ~MediaController();

  void handleEarDetection(EarDetection*);
  bool isActiveOutputDeviceAirPods();
  void handleConversationalAwareness(const QByteArray &data);
  void endConversation() { m_pulseAudio->restoreAfterConversation(); }
  void activateA2dpProfile();
  void removeAudioOutputDevice();
  void setConnectedDeviceMacAddress(const QString &macAddress);

  void setEarDetectionBehavior(EarDetectionBehavior behavior);
  inline EarDetectionBehavior getEarDetectionBehavior() const { return earDetectionBehavior; }

  void play();
  void pause();

private:
  void tryActivateA2dpProfile(bool allowRetry);
  QString getPreferredA2dpProfile();
  QString getAudioDeviceName();
  QTimer m_profileRetry{this};

  QHash<QString, QString> pausedByAppServices;
  QString connectedDeviceMacAddress;
  EarDetectionBehavior earDetectionBehavior = PauseWhenOneRemoved;
  QString m_deviceOutputName;
  PulseAudioController *m_pulseAudio = nullptr;
  QString m_cachedA2dpProfile;
};

#endif // MEDIACONTROLLER_H
