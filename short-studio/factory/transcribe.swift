import AVFoundation
import Foundation
import Speech

struct TimedRun: Encodable {
    let text: String
    let start: Double
    let end: Double
}

enum TranscriptionError: Error {
    case missingInstalledLocale
}

@main struct Transcribe {
    static func main() async {
        do {
            try await transcribe()
        } catch TranscriptionError.missingInstalledLocale {
            FileHandle.standardError.write(Data("No installed on-device transcription asset for this locale.\n".utf8))
            exit(2)
        } catch {
            FileHandle.standardError.write(Data("Local speech recognition failed: \(error.localizedDescription)\n".utf8))
            exit(1)
        }
    }

    static func transcribe() async throws {
        guard #available(macOS 26.0, *), SpeechTranscriber.isAvailable,
              let locale = await SpeechTranscriber.supportedLocale(equivalentTo: Locale(identifier: CommandLine.arguments[1])),
              await SpeechTranscriber.installedLocales.contains(locale) else {
            throw TranscriptionError.missingInstalledLocale
        }
        if CommandLine.arguments.count == 2 { return }

        let transcriber = SpeechTranscriber(
            locale: locale, transcriptionOptions: [], reportingOptions: [], attributeOptions: [.audioTimeRange]
        )
        let input = try AVAudioFile(forReading: URL(fileURLWithPath: CommandLine.arguments[2]))
        let analyzer = SpeechAnalyzer(modules: [transcriber])
        async let runs: [TimedRun] = collect(transcriber)
        do {
            try await analyzer.start(inputAudioFile: input, finishAfterFile: true)
        } catch {
            await analyzer.cancelAndFinishNow()
            throw error
        }
        let data = try await JSONEncoder().encode(runs)
        FileHandle.standardOutput.write(data)
    }

    @available(macOS 26.0, *)
    static func collect(_ transcriber: SpeechTranscriber) async throws -> [TimedRun] {
        var runs: [TimedRun] = []
        for try await result in transcriber.results where result.isFinal {
            for run in result.text.runs {
                let text = String(result.text[run.range].characters)
                guard !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { continue }
                let range = run.audioTimeRange
                runs.append(TimedRun(text: text, start: range?.start.seconds ?? -1, end: range?.end.seconds ?? -1))
            }
        }
        return runs
    }
}
