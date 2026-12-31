import UIKit
import Capacitor
import FirebaseCore
import FirebaseMessaging

// Notifications: the server sends through Firebase, so the app must hand the web page a Firebase address for this
// phone, not Apple's raw one. Firebase's settings file (GoogleService-Info.plist) is never in the repo: the build
// copies it into App/firebase/. Without it Firebase stays off and the page is told notifications aren't ready.
class AppDelegate: NSObject, UIApplicationDelegate {
    static let firebaseSettings = Bundle.main.path(forResource: "GoogleService-Info", ofType: "plist", inDirectory: "firebase")
        .flatMap { FirebaseOptions(contentsOfFile: $0) }
    private var firebaseReady = false

    func application(_ application: UIApplication, didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        if let options = Self.firebaseSettings {
            FirebaseApp.configure(options: options)
            firebaseReady = true
        }
        return true
    }

    func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
        guard firebaseReady else {
            NotificationCenter.default.post(name: .capacitorDidFailToRegisterForRemoteNotifications,
                                            object: NSError(domain: "FitnessSquad", code: 1,
                                                            userInfo: [NSLocalizedDescriptionKey: "Notifications aren't set up in this build"]))
            return
        }
        Messaging.messaging().apnsToken = deviceToken
        Messaging.messaging().token { token, error in
            if let token = token {
                NotificationCenter.default.post(name: .capacitorDidRegisterForRemoteNotifications, object: token)
            } else {
                NotificationCenter.default.post(name: .capacitorDidFailToRegisterForRemoteNotifications,
                                                object: error ?? NSError(domain: "FitnessSquad", code: 2))
            }
        }
    }

    func application(_ application: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) {
        NotificationCenter.default.post(name: .capacitorDidFailToRegisterForRemoteNotifications, object: error)
    }

    func application(
        _ application: UIApplication,
        configurationForConnecting connectingSceneSession: UISceneSession,
        options: UIScene.ConnectionOptions
    ) -> UISceneConfiguration {
        let configuration = UISceneConfiguration(name: nil, sessionRole: connectingSceneSession.role)
        configuration.delegateClass = SceneDelegate.self
        return configuration
    }

    func application(
        _ application: UIApplication,
        supportedInterfaceOrientationsFor window: UIWindow?
    ) -> UIInterfaceOrientationMask {
        ApplicationDelegateProxy.shared.application(application, supportedInterfaceOrientationsFor: window)
    }
}
